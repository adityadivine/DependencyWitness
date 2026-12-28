"""Strictly read-only domain tools for bounded agentic investigations."""
from __future__ import annotations

import re
from typing import Any

from dependencywitness.ai.agents.tools.evidence_tools import search_evidence_tool
from dependencywitness.ai.indexing.index_manager import IndexManager
from dependencywitness.ai.retrieval.hybrid import RetrievalHit

_SEMVER_RE = re.compile(
    r"^v?(\d+)\.(\d+)\.(\d+)(?:-([0-9A-Za-z.-]+))?(?:\+([0-9A-Za-z.-]+))?$"
)


def _dedupe_hits(hits: list[RetrievalHit], top_k: int) -> list[RetrievalHit]:
    seen: set[str] = set()
    ordered: list[RetrievalHit] = []
    for hit in sorted(hits, key=lambda h: h.score, reverse=True):
        if hit.chunk_id in seen:
            continue
        seen.add(hit.chunk_id)
        ordered.append(hit)
        if len(ordered) >= top_k:
            break
    return ordered


def search_compatibility_tool(
    manager: IndexManager,
    index_id: str,
    query: str,
    *,
    top_k: int = 8,
    max_candidates: int = 30,
    repository_id: str | None = None,
    cutoff_timestamp: str | None = None,
) -> list[RetrievalHit]:
    """Read-only search over compatibility findings and recorded experiment results."""
    findings = search_evidence_tool(
        manager,
        index_id,
        query,
        top_k=top_k,
        max_candidates=max_candidates,
        source_type="finding",
        repository_id=repository_id,
        cutoff_timestamp=cutoff_timestamp,
    )
    experiments = search_evidence_tool(
        manager,
        index_id,
        query,
        top_k=top_k,
        max_candidates=max_candidates,
        source_type="experiment",
        repository_id=repository_id,
        cutoff_timestamp=cutoff_timestamp,
    )
    return _dedupe_hits([*findings, *experiments], top_k=top_k)


def search_git_history_tool(
    manager: IndexManager,
    index_id: str,
    query: str,
    *,
    top_k: int = 8,
    max_candidates: int = 30,
    repository_id: str | None = None,
    cutoff_timestamp: str | None = None,
) -> list[RetrievalHit]:
    """Read-only search over indexed commit history and historical manifests."""
    commits = search_evidence_tool(
        manager,
        index_id,
        query,
        top_k=top_k,
        max_candidates=max_candidates,
        source_type="git_commit",
        repository_id=repository_id,
        cutoff_timestamp=cutoff_timestamp,
    )
    manifests = search_evidence_tool(
        manager,
        index_id,
        query,
        top_k=top_k,
        max_candidates=max_candidates,
        source_type="manifest",
        repository_id=repository_id,
        cutoff_timestamp=cutoff_timestamp,
    )
    return _dedupe_hits([*commits, *manifests], top_k=top_k)


def search_github_evidence_tool(
    manager: IndexManager,
    index_id: str,
    query: str,
    *,
    top_k: int = 8,
    max_candidates: int = 30,
    repository_id: str | None = None,
    cutoff_timestamp: str | None = None,
) -> list[RetrievalHit]:
    """Read-only search over indexed release notes, docs, and source code."""
    docs = search_evidence_tool(
        manager,
        index_id,
        query,
        top_k=top_k,
        max_candidates=max_candidates,
        source_type="release_note",
        repository_id=repository_id,
        cutoff_timestamp=cutoff_timestamp,
    )
    source = search_evidence_tool(
        manager,
        index_id,
        query,
        top_k=top_k,
        max_candidates=max_candidates,
        source_type="source_code",
        repository_id=repository_id,
        cutoff_timestamp=cutoff_timestamp,
    )
    return _dedupe_hits([*docs, *source], top_k=top_k)


def _parse_semver(version: str) -> tuple[int, int, int] | None:
    match = _SEMVER_RE.match(version.strip())
    if not match:
        return None
    return (int(match.group(1)), int(match.group(2)), int(match.group(3)))


def evaluate_package_semver_tool(version: str, range_spec: str) -> dict[str, Any]:
    """Deterministic read-only semver check for common npm range expressions."""
    parsed = _parse_semver(version)
    cleaned = range_spec.strip()
    if parsed is None:
        return {
            "version": version,
            "range": cleaned,
            "satisfies": False,
            "reason": "invalid_version",
        }
    if not cleaned or cleaned in ("*", "x", "X"):
        return {
            "version": version,
            "range": cleaned,
            "satisfies": True,
            "reason": "wildcard",
        }
    if cleaned.startswith("^"):
        base = _parse_semver(cleaned[1:])
        if base is None:
            return {"version": version, "range": cleaned, "satisfies": False, "reason": "unsupported_range"}
        if base[0] > 0:
            ok = parsed >= base and parsed[0] == base[0]
        elif base[1] > 0:
            ok = parsed >= base and parsed[0] == 0 and parsed[1] == base[1]
        else:
            ok = parsed == base
        return {"version": version, "range": cleaned, "satisfies": ok, "reason": "caret"}
    if cleaned.startswith("~"):
        base = _parse_semver(cleaned[1:])
        if base is None:
            return {"version": version, "range": cleaned, "satisfies": False, "reason": "unsupported_range"}
        ok = parsed >= base and parsed[0] == base[0] and parsed[1] == base[1]
        return {"version": version, "range": cleaned, "satisfies": ok, "reason": "tilde"}
    for op in (">=", "<=", ">", "<", "="):
        if cleaned.startswith(op):
            base = _parse_semver(cleaned[len(op) :])
            if base is None:
                return {"version": version, "range": cleaned, "satisfies": False, "reason": "unsupported_range"}
            ok = {
                ">=": parsed >= base,
                "<=": parsed <= base,
                ">": parsed > base,
                "<": parsed < base,
                "=": parsed == base,
            }[op]
            return {"version": version, "range": cleaned, "satisfies": ok, "reason": f"op:{op}"}
    exact = _parse_semver(cleaned)
    if exact is not None:
        return {"version": version, "range": cleaned, "satisfies": parsed == exact, "reason": "exact"}
    return {"version": version, "range": cleaned, "satisfies": False, "reason": "unsupported_range"}
