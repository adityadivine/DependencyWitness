"""Metadata and historical cutoff filters preventing temporal information leakage."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any


def parse_timestamp(value: str | None) -> datetime | None:
    if not value or not isinstance(value, str):
        return None
    normalized = value.strip()
    if normalized.endswith("Z"):
        normalized = normalized[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


@dataclass(frozen=True)
class RetrievalFilter:
    """Strict metadata filter applied to semantic, keyword, and hybrid hits."""

    repository_id: str | None = None
    package_name: str | None = None
    package_version: str | None = None
    commit_sha: str | None = None
    source_type: str | None = None
    language: str | None = None
    investigation_id: str | None = None
    cutoff_timestamp: str | None = None

    def matches(self, metadata: dict[str, Any]) -> bool:
        for field_name in (
            "repository_id",
            "package_name",
            "package_version",
            "commit_sha",
            "source_type",
            "language",
            "investigation_id",
        ):
            expected = getattr(self, field_name)
            if expected is not None and metadata.get(field_name) != expected:
                return False
        if self.cutoff_timestamp is not None:
            cutoff = parse_timestamp(self.cutoff_timestamp)
            source_ts = parse_timestamp(metadata.get("source_timestamp"))
            # Fail closed: if a cutoff is requested and timestamp is missing or
            # strictly after the cutoff, exclude the chunk to prevent leakage.
            if cutoff is None or source_ts is None or source_ts > cutoff:
                return False
        return True
