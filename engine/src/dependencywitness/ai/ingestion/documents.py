"""Document ingestion, normalization, secret redaction and hashing for RAG."""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from typing import Any

from dependencywitness.ai.exceptions import AIError
from dependencywitness.experiment import redact_text

MAX_DOCUMENT_BYTES = 1024 * 1024
_EXCESS_BLANKS = re.compile(r"\n{3,}")


@dataclass(frozen=True)
class EvidenceDocument:
    document_id: str
    content: str
    source_type: str
    investigation_id: str
    content_hash: str
    repository_id: str | None = None
    package_name: str | None = None
    package_version: str | None = None
    commit_sha: str | None = None
    file_path: str | None = None
    source_url: str | None = None
    source_timestamp: str | None = None
    retrieved_at: str | None = None
    evidence_id: str | None = None
    language: str | None = None


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def normalize_text(text: str) -> str:
    """Normalize line endings, reject binary NUL bytes, and redact secret patterns."""
    if not isinstance(text, str):
        raise AIError("Document content must be text.")
    if "\x00" in text:
        raise AIError("Binary document content containing NUL bytes is excluded.")
    encoded = text.encode("utf-8")
    if len(encoded) > MAX_DOCUMENT_BYTES:
        raise AIError("Document exceeds the 1 MiB ingestion limit.")
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    normalized = "\n".join(line.rstrip() for line in normalized.split("\n"))
    normalized = _EXCESS_BLANKS.sub("\n\n", normalized).strip()
    return redact_text(normalized)


def make_document(
    *,
    document_id: str,
    content: str,
    source_type: str,
    investigation_id: str,
    repository_id: str | None = None,
    package_name: str | None = None,
    package_version: str | None = None,
    commit_sha: str | None = None,
    file_path: str | None = None,
    source_url: str | None = None,
    source_timestamp: str | None = None,
    retrieved_at: str | None = None,
    evidence_id: str | None = None,
    language: str | None = None,
) -> EvidenceDocument | None:
    cleaned = normalize_text(content)
    if not cleaned:
        return None
    return EvidenceDocument(
        document_id=document_id,
        content=cleaned,
        source_type=source_type,
        investigation_id=investigation_id,
        content_hash=sha256_text(cleaned),
        repository_id=repository_id,
        package_name=package_name,
        package_version=package_version,
        commit_sha=commit_sha,
        file_path=file_path,
        source_url=source_url,
        source_timestamp=source_timestamp,
        retrieved_at=retrieved_at,
        evidence_id=evidence_id,
        language=language,
    )


def ingest_investigation(data: dict[str, Any]) -> list[EvidenceDocument]:
    """Convert a validated investigation-v1 artifact into normalized documents."""
    if not isinstance(data, dict) or "id" not in data:
        raise AIError("Invalid investigation artifact for ingestion.")
    inv_id = str(data["id"])
    package = data.get("package") if isinstance(data.get("package"), dict) else {}
    package_name = str(package.get("name")) if package.get("name") else None
    evidence_map = {
        str(item["id"]): item
        for item in (data.get("evidence") or [])
        if isinstance(item, dict) and "id" in item
    }
    docs: list[EvidenceDocument] = []

    for release in data.get("releases") or []:
        if not isinstance(release, dict) or "version" not in release:
            continue
        ev_id = str(release.get("evidenceId") or "")
        ev = evidence_map.get(ev_id, {})
        version = str(release["version"])
        content = (
            f"Release {package_name or 'package'}@{version}\n"
            f"Published: {release.get('publishedAt', 'unknown')}\n"
            f"Source: {ev.get('sourceUrl', '')}"
        )
        doc = make_document(
            document_id=f"{inv_id}:release:{version}",
            content=content,
            source_type="release_note",
            investigation_id=inv_id,
            package_name=package_name,
            package_version=version,
            source_url=ev.get("sourceUrl"),
            source_timestamp=release.get("publishedAt"),
            retrieved_at=ev.get("retrievedAt"),
            evidence_id=ev_id or None,
        )
        if doc:
            docs.append(doc)

    for snapshot in data.get("snapshots") or []:
        if not isinstance(snapshot, dict) or "id" not in snapshot:
            continue
        snap_id = str(snapshot["id"])
        ev_id = str(snapshot.get("evidenceId") or "")
        ev = evidence_map.get(ev_id, {})
        declarations = snapshot.get("declarations") or []
        lines = [
            f"Manifest snapshot {snap_id}",
            f"Repository: {snapshot.get('repositoryId', 'unknown')}",
            f"Commit: {snapshot.get('commitSha', '')}",
            f"Committed: {snapshot.get('committedAt', '')}",
            f"Path: {snapshot.get('manifestPath', '')}",
        ]
        if declarations:
            lines.append("Declarations:")
            for decl in declarations:
                if isinstance(decl, dict):
                    lines.append(
                        f"- {decl.get('category', 'dependencies')}: "
                        f"{decl.get('name', '')} {decl.get('range', '')}"
                    )
        else:
            lines.append("Declarations: none recorded (evidence gap)")
        doc = make_document(
            document_id=f"{inv_id}:snapshot:{snap_id}",
            content="\n".join(lines),
            source_type="manifest",
            investigation_id=inv_id,
            repository_id=snapshot.get("repositoryId"),
            package_name=package_name,
            commit_sha=snapshot.get("commitSha"),
            file_path=snapshot.get("manifestPath"),
            source_url=ev.get("sourceUrl"),
            source_timestamp=snapshot.get("committedAt"),
            retrieved_at=ev.get("retrievedAt"),
            evidence_id=ev_id or None,
            language="json",
        )
        if doc:
            docs.append(doc)

    for finding in data.get("findings") or []:
        if not isinstance(finding, dict) or "id" not in finding:
            continue
        finding_id = str(finding["id"])
        ev_ids = [str(item) for item in (finding.get("evidenceIds") or [])]
        primary_ev = evidence_map.get(ev_ids[0], {}) if ev_ids else {}
        limitations = finding.get("limitations") or []
        lines = [
            f"Finding {finding_id}",
            f"Repository: {finding.get('repository', 'unknown')}",
            f"Release: {finding.get('release', 'unknown')}",
            f"Status: {finding.get('status', 'unknown')}",
            f"Method: {finding.get('method', 'unknown')}",
            f"Evidence IDs: {', '.join(ev_ids)}",
        ]
        if limitations:
            lines.append("Limitations:")
            for item in limitations:
                lines.append(f"- {item}")
        doc = make_document(
            document_id=f"{inv_id}:finding:{finding_id}",
            content="\n".join(lines),
            source_type="finding",
            investigation_id=inv_id,
            repository_id=finding.get("repository"),
            package_name=package_name,
            package_version=finding.get("release"),
            source_url=primary_ev.get("sourceUrl"),
            source_timestamp=primary_ev.get("retrievedAt") or data.get("createdAt"),
            retrieved_at=primary_ev.get("retrievedAt"),
            evidence_id=ev_ids[0] if ev_ids else None,
        )
        if doc:
            docs.append(doc)

    for experiment in data.get("experiments") or []:
        if not isinstance(experiment, dict) or "id" not in experiment:
            continue
        exp_id = str(experiment["id"])
        lines = [
            f"Experiment {exp_id}",
            f"Baseline version: {experiment.get('baselineVersion', 'unknown')}",
            f"Candidate version: {experiment.get('targetVersion', 'unknown')}",
            f"Environment: {experiment.get('environment', 'unknown')}",
        ]
        for role in ("baseline", "modified"):
            run = experiment.get(role)
            if not isinstance(run, dict):
                continue
            lines.append(
                f"{role}: status={run.get('status', run.get('outcome', 'unknown'))} "
                f"outcome={run.get('outcome', 'unknown')}"
            )
            for cmd in run.get("commandResults") or []:
                if not isinstance(cmd, dict):
                    continue
                lines.append(
                    f"  command {cmd.get('id')} ({cmd.get('phase')}): "
                    f"status={cmd.get('status')} exit={cmd.get('exitCode')}"
                )
                stdout = cmd.get("stdout") or ""
                stderr = cmd.get("stderr") or ""
                if stdout:
                    lines.append("  stdout: " + stdout[:2000])
                if stderr:
                    lines.append("  stderr: " + stderr[:2000])
        limitations = experiment.get("limitations") or []
        if limitations:
            lines.append("Limitations:")
            for item in limitations:
                lines.append(f"- {item}")
        base_ev_id = (
            experiment.get("baseline", {}).get("evidenceId")
            if isinstance(experiment.get("baseline"), dict)
            else None
        )
        base_ev = evidence_map.get(str(base_ev_id or ""), {})
        doc = make_document(
            document_id=f"{inv_id}:experiment:{exp_id}",
            content="\n".join(lines),
            source_type="experiment",
            investigation_id=inv_id,
            package_name=package_name,
            package_version=experiment.get("targetVersion"),
            source_url=base_ev.get("sourceUrl"),
            source_timestamp=experiment.get("approvedAt") or base_ev.get("retrievedAt"),
            retrieved_at=base_ev.get("retrievedAt"),
            evidence_id=str(base_ev_id) if base_ev_id else None,
        )
        if doc:
            docs.append(doc)

    return docs


def load_investigation_json(path: str) -> dict[str, Any]:
    with open(path, encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise AIError("Investigation file must contain a JSON object.")
    return data
