"""Build portable investigation artifacts from local Git evidence."""
import re
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from dependencywitness.history import history


def investigate(repository: Path, package: str, manifest: str, limit: int) -> dict:
    now = datetime.now(UTC).isoformat()
    identity = str(uuid4())
    url = f"https://local.invalid/investigations/{identity}"
    result = {
        "schemaVersion": "1.0.0", "id": identity, "createdAt": now,
        "package": {"ecosystem": "npm", "name": package},
        "repositories": [{"id": identity, "owner": "local", "name": "repository", "url": url}],
        "evidence": [], "snapshots": [], "findings": [], "releases": [], "experiments": [],
    }
    for item in history(repository, manifest, limit, package):
        declarations = []
        limitations = [item.limitation] if item.limitation else []
        for declaration in item.declarations:
            value = declaration["range"]
            if not re.fullmatch(r"[0-9xXvV.*~^<>=| +\t-]+", value):
                limitations.append("Non-numeric declaration omitted for privacy.")
                continue
            declarations.append(declaration)
        evidence_id = f"evidence:{item.sha}"
        evidence = {"id": evidence_id, "sourceUrl": f"{url}/{item.sha}",
                    "retrievedAt": now, "commitSha": item.sha, "path": manifest}
        if item.digest:
            evidence["sha256"] = item.digest
        result["evidence"].append(evidence)
        snapshot_id = f"snapshot:{item.sha}"
        result["snapshots"].append({
            "id": snapshot_id, "repositoryId": identity, "commitSha": item.sha,
            "committedAt": item.committed_at, "manifestPath": manifest,
            "evidenceId": evidence_id, "declarations": declarations,
        })
        result["findings"].append({
            "id": f"finding:{item.sha}", "repository": "local/repository",
            "release": "not evaluated", "status": "inconclusive" if limitations else "untested",
            "method": "none", "evidenceIds": [evidence_id], "snapshotId": snapshot_id,
            "limitations": list(dict.fromkeys(limitations + ["No candidate release or runtime test evaluated."])),
        })
    return result
