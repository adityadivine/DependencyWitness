"""Safe, bounded raw repository ingestion for README, docs, manifests, source, and logs."""
from __future__ import annotations

import fnmatch
import os
from collections.abc import Sequence
from pathlib import Path

from dependencywitness.ai.exceptions import AIError
from dependencywitness.ai.ingestion.documents import (
    MAX_DOCUMENT_BYTES,
    EvidenceDocument,
    make_document,
)

EXCLUDED_DIRS = frozenset(
    {
        ".git",
        ".hg",
        ".svn",
        "node_modules",
        "dist",
        "build",
        "out",
        "coverage",
        ".next",
        ".nuxt",
        ".turbo",
        ".cache",
        ".venv",
        "venv",
        "__pycache__",
        ".pytest_cache",
        ".ruff_cache",
    }
)

SENSITIVE_PATTERNS = (
    ".env",
    ".env.*",
    "*.pem",
    "*.key",
    "*.p12",
    "*.pfx",
    "id_rsa*",
    "id_ed25519*",
    "credentials*",
    ".npmrc",
    ".netrc",
    ".pypirc",
    "*.secret",
    "secrets.*",
)

SKIP_SUFFIXES = frozenset(
    {
        ".min.js",
        ".min.css",
        ".map",
        ".png",
        ".jpg",
        ".jpeg",
        ".gif",
        ".webp",
        ".svg",
        ".ico",
        ".woff",
        ".woff2",
        ".ttf",
        ".otf",
        ".eot",
        ".pdf",
        ".zip",
        ".tar",
        ".gz",
        ".tgz",
        ".7z",
        ".wasm",
        ".exe",
        ".dll",
        ".so",
        ".dylib",
        ".sqlite",
        ".sqlite3",
        ".db",
        ".lockb",
        ".bin",
    }
)

_LOCKFILES = frozenset({"package-lock.json", "pnpm-lock.yaml", "yarn.lock"})
_SOURCE_LANGUAGES: dict[str, str] = {
    ".js": "javascript",
    ".mjs": "javascript",
    ".cjs": "javascript",
    ".jsx": "javascript",
    ".ts": "typescript",
    ".mts": "typescript",
    ".cts": "typescript",
    ".tsx": "typescript",
}


def _is_sensitive_name(filename: str) -> bool:
    lowered = filename.lower()
    return any(fnmatch.fnmatch(lowered, pat) for pat in SENSITIVE_PATTERNS)


def _is_skipped_suffix(filename: str) -> bool:
    lowered = filename.lower()
    return any(lowered.endswith(suffix) for suffix in SKIP_SUFFIXES)


def classify_repo_file(rel_posix: str) -> tuple[str, str | None] | None:
    """Return ``(source_type, language)`` for supported repository files, or ``None``."""
    name = rel_posix.rsplit("/", 1)[-1]
    lowered = name.lower()
    if _is_sensitive_name(name) or _is_skipped_suffix(name):
        return None
    if lowered == "package.json":
        return ("manifest", "json")
    if lowered in _LOCKFILES:
        lang = "json" if lowered.endswith(".json") else "yaml" if lowered.endswith(".yaml") else None
        return ("manifest", lang)
    if lowered.startswith(("changelog", "release", "changes", "history")) and lowered.endswith(
        (".md", ".txt", ".rst", "")
    ):
        return ("release_note", "markdown" if lowered.endswith(".md") else None)
    if lowered.startswith("readme") and lowered.endswith((".md", ".txt", ".rst", "")):
        return ("documentation", "markdown" if lowered.endswith(".md") else None)
    if lowered.endswith((".md", ".mdx", ".rst")):
        return ("documentation", "markdown")
    if lowered.endswith(".log"):
        return ("execution_log", None)
    suffix = Path(lowered).suffix
    if suffix in _SOURCE_LANGUAGES:
        return ("source_code", _SOURCE_LANGUAGES[suffix])
    return None


def _resolve_safe_candidate(root_resolved: Path, candidate: Path) -> Path | None:
    if candidate.is_symlink():
        return None
    try:
        resolved = candidate.resolve(strict=True)
    except OSError:
        return None
    if not resolved.is_relative_to(root_resolved) or not resolved.is_file():
        return None
    return resolved


def _read_bounded_utf8(path: Path, max_bytes: int) -> str | None:
    try:
        size = path.stat().st_size
    except OSError:
        return None
    if size <= 0 or size > max_bytes:
        return None
    try:
        raw = path.read_bytes()
    except OSError:
        return None
    if len(raw) > max_bytes or b"\x00" in raw:
        return None
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return None


def ingest_repository_files(
    root: Path | str,
    *,
    investigation_id: str,
    repository_id: str | None = None,
    commit_sha: str | None = None,
    source_timestamp: str | None = None,
    selected_paths: Sequence[str] | None = None,
    max_files: int = 100,
    max_file_bytes: int = MAX_DOCUMENT_BYTES,
    max_total_bytes: int = 5 * 1024 * 1024,
) -> list[EvidenceDocument]:
    """Safely ingest supported text files from a local repository directory.

    Refuses symlinks, path traversal outside ``root``, sensitive files,
    dependency/build directories, binary/generated artifacts, and oversized inputs.
    """
    if max_files < 1:
        raise AIError("max_files must be at least 1.")
    if max_file_bytes < 1 or max_file_bytes > MAX_DOCUMENT_BYTES:
        raise AIError("max_file_bytes must be between 1 and MAX_DOCUMENT_BYTES.")
    if max_total_bytes < 1:
        raise AIError("max_total_bytes must be at least 1.")

    root_path = Path(root)
    if root_path.is_symlink():
        raise AIError("Repository root must not be a symlink.")
    try:
        root_resolved = root_path.resolve(strict=True)
    except OSError as exc:
        raise AIError(f"Repository root is not accessible: {root}") from exc
    if not root_resolved.is_dir():
        raise AIError("Repository root must be a directory.")

    repo_label = repository_id or root_resolved.name
    candidates: list[tuple[str, Path]] = []

    if selected_paths is not None:
        for rel in selected_paths:
            if not isinstance(rel, str) or not rel.strip():
                raise AIError("Selected path entries must be non-empty strings.")
            if "\x00" in rel:
                raise AIError("Selected path contains invalid NUL byte.")
            rel_path = Path(rel)
            if rel.startswith(("/", "\\")) or rel_path.is_absolute():
                raise AIError(f"Selected path must be relative to repository root: {rel}")
            joined = root_resolved / rel_path
            resolved = _resolve_safe_candidate(root_resolved, joined)
            if resolved is None:
                raise AIError(f"Selected path escapes root, is a symlink, or does not exist: {rel}")
            rel_posix = resolved.relative_to(root_resolved).as_posix()
            if any(part in EXCLUDED_DIRS for part in rel_posix.split("/")[:-1]):
                continue
            candidates.append((rel_posix, resolved))
    else:
        for dirpath, dirnames, filenames in os.walk(root_resolved, followlinks=False):
            dirnames[:] = sorted(
                d
                for d in dirnames
                if d not in EXCLUDED_DIRS and not (Path(dirpath) / d).is_symlink()
            )
            base = Path(dirpath)
            for fname in sorted(filenames):
                candidate = base / fname
                resolved = _resolve_safe_candidate(root_resolved, candidate)
                if resolved is None:
                    continue
                rel_posix = resolved.relative_to(root_resolved).as_posix()
                candidates.append((rel_posix, resolved))

    docs: list[EvidenceDocument] = []
    total_bytes = 0
    for rel_posix, file_path in candidates:
        if len(docs) >= max_files:
            break
        classified = classify_repo_file(rel_posix)
        if classified is None:
            continue
        source_type, language = classified
        remaining = max_total_bytes - total_bytes
        if remaining <= 0:
            break
        text = _read_bounded_utf8(file_path, min(max_file_bytes, remaining))
        if text is None:
            continue
        doc = make_document(
            document_id=f"{investigation_id}:repo:{rel_posix}",
            content=text,
            source_type=source_type,
            investigation_id=investigation_id,
            repository_id=repo_label,
            commit_sha=commit_sha,
            file_path=rel_posix,
            source_timestamp=source_timestamp,
            language=language,
        )
        if doc is None:
            continue
        total_bytes += len(text.encode("utf-8"))
        docs.append(doc)
    return docs
