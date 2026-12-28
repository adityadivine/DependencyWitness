from typing import Any

from jsonschema import Draft202012Validator, FormatChecker


def validate_investigation(data: Any, schema: dict[str, Any]) -> None:
    """Validate against the caller-supplied canonical investigation schema."""
    Draft202012Validator.check_schema(schema)
    Draft202012Validator(schema, format_checker=FormatChecker()).validate(data)


def check_evidence_references(data: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    ids: set[str] = set()
    for item in data["evidence"]:
        if item["id"] in ids:
            errors.append("Duplicate evidence ID: " + item["id"])
        ids.add(item["id"])
    findings: set[str] = set()
    for finding in data["findings"]:
        if finding["id"] in findings:
            errors.append("Duplicate finding ID: " + finding["id"])
        findings.add(finding["id"])
        for evidence_id in finding["evidenceIds"]:
            if evidence_id not in ids:
                errors.append("Unknown evidence ID: " + evidence_id)
    return errors


def check_historical_references(data: dict[str, Any]) -> list[str]:
    errors = check_evidence_references(data)
    evidence = {item["id"] for item in data["evidence"]}

    def index(items: list[dict[str, Any]], label: str) -> dict[str, Any]:
        result = {}
        for item in items:
            if item["id"] in result:
                errors.append(f"Duplicate {label} ID: {item['id']}")
            result[item["id"]] = item
        return result

    repos = index(data.get("repositories", []), "repository")
    snapshots = index(data.get("snapshots", []), "snapshot")
    experiments = index(data.get("experiments", []), "experiment")

    def check(ok: bool, message: str) -> None:
        if not ok:
            errors.append(message)

    for release in data.get("releases", []):
        check(release["evidenceId"] in evidence,
              "Unknown release evidence: " + release["evidenceId"])
    for snapshot in snapshots.values():
        check(snapshot["repositoryId"] in repos,
              "Unknown repository: " + snapshot["repositoryId"])
        check(snapshot["evidenceId"] in evidence,
              "Unknown snapshot evidence: " + snapshot["evidenceId"])
    for experiment in experiments.values():
        check(experiment["snapshotId"] in snapshots,
              "Unknown experiment snapshot: " + experiment["snapshotId"])
        for run in (experiment["baseline"], experiment["modified"]):
            check(run["evidenceId"] in evidence,
                  "Unknown experiment evidence: " + run["evidenceId"])
    for finding in data["findings"]:
        if finding.get("snapshotId"):
            check(finding["snapshotId"] in snapshots,
                  "Unknown finding snapshot: " + finding["snapshotId"])
        if finding["status"] in ("verified_compatible", "verified_incompatible"):
            experiment = experiments.get(finding.get("experimentId", ""))
            expected = "passed" if finding["status"] == "verified_compatible" else "failed"
            valid = (
                experiment is not None
                and experiment["snapshotId"] == finding.get("snapshotId")
                and experiment["targetVersion"] == finding["release"]
                and experiment["baseline"]["outcome"] == "passed"
                and experiment["modified"]["outcome"] == expected
                and experiment["baseline"]["evidenceId"] in finding["evidenceIds"]
                and experiment["modified"]["evidenceId"] in finding["evidenceIds"]
            )
            check(valid, "Invalid verified experiment: " + finding["id"])
    return errors
