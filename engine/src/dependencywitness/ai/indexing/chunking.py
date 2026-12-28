"""Content-aware chunking strategies preserving source metadata and line ranges."""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from dependencywitness.ai.ingestion.documents import EvidenceDocument, sha256_text

_MARKDOWN_HEADING = re.compile(r"^#{1,6}\s+")
_CODE_BOUNDARY = re.compile(
    r"^(?:export\s+)?(?:async\s+)?(?:function|class|interface|type|const)\s+[A-Za-z_$][A-Za-z0-9_$]*"
)
_DIFF_BOUNDARY = re.compile(r"^(?:diff --git |commit [a-f0-9]{7,40})")
_LOG_BOUNDARY = re.compile(r"^(?:ERROR|FAIL|FAILED|Traceback|===|---|\[\d{4}-\d{2}-\d{2})")


@dataclass(frozen=True)
class EvidenceChunk:
    chunk_id: str
    document_id: str
    content: str
    content_hash: str
    line_start: int
    line_end: int
    metadata: dict[str, Any]


def _metadata_for(doc: EvidenceDocument, line_start: int, line_end: int) -> dict[str, Any]:
    return {
        "document_id": doc.document_id,
        "investigation_id": doc.investigation_id,
        "source_type": doc.source_type,
        "repository_id": doc.repository_id,
        "package_name": doc.package_name,
        "package_version": doc.package_version,
        "commit_sha": doc.commit_sha,
        "file_path": doc.file_path,
        "source_url": doc.source_url,
        "source_timestamp": doc.source_timestamp,
        "retrieved_at": doc.retrieved_at,
        "evidence_id": doc.evidence_id,
        "language": doc.language,
        "line_start": line_start,
        "line_end": line_end,
    }


def _split_by_pattern(
    lines: list[str], pattern: re.Pattern[str], max_chars: int
) -> list[tuple[int, int, str]]:
    if not lines:
        return []
    blocks: list[tuple[int, int, str]] = []
    start = 0
    size = 0
    for idx, line in enumerate(lines):
        boundary = idx > start and bool(pattern.match(line))
        if boundary or (size + len(line) + 1 > max_chars and idx > start):
            text = "\n".join(lines[start:idx]).strip()
            if text:
                blocks.append((start + 1, idx, text))
            start = idx
            size = 0
        size += len(line) + 1
    tail = "\n".join(lines[start:]).strip()
    if tail:
        blocks.append((start + 1, len(lines), tail))
    return blocks


def chunk_document(
    doc: EvidenceDocument, *, max_chars: int = 1200
) -> list[EvidenceChunk]:
    """Split an ``EvidenceDocument`` using a content-aware strategy."""
    if max_chars < 100:
        raise ValueError("max_chars must be at least 100.")
    lines = doc.content.split("\n")
    if doc.source_type in ("documentation", "release_note"):
        segments = _split_by_pattern(lines, _MARKDOWN_HEADING, max_chars)
    elif doc.source_type == "source_code":
        segments = _split_by_pattern(lines, _CODE_BOUNDARY, max_chars)
    elif doc.source_type == "git_commit":
        segments = _split_by_pattern(lines, _DIFF_BOUNDARY, max_chars)
    elif doc.source_type in ("execution_log", "experiment"):
        segments = _split_by_pattern(lines, _LOG_BOUNDARY, max_chars)
    else:
        segments = _split_by_pattern(lines, re.compile(r"^\s*$"), max_chars)

    chunks: list[EvidenceChunk] = []
    for index, (line_start, line_end, text) in enumerate(segments):
        content_hash = sha256_text(text)
        chunk_id = f"{doc.document_id}:chunk:{index}:{content_hash[:12]}"
        chunks.append(
            EvidenceChunk(
                chunk_id=chunk_id,
                document_id=doc.document_id,
                content=text,
                content_hash=content_hash,
                line_start=line_start,
                line_end=line_end,
                metadata=_metadata_for(doc, line_start, line_end),
            )
        )
    return chunks
