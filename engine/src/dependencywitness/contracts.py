from datetime import datetime
from typing import Any
from urllib.parse import urlparse

from jsonschema import Draft202012Validator, FormatChecker

_FORMAT_CHECKER = FormatChecker()


@_FORMAT_CHECKER.checks("date-time")
def _check_datetime(value: object) -> bool:
    if not isinstance(value, str) or "T" not in value and "t" not in value:
        return False
    normalized = value[:-1] + "+00:00" if value.endswith(("Z", "z")) else value
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError:
        return False
    return parsed.tzinfo is not None


@_FORMAT_CHECKER.checks("uri")
def _check_uri(value: object) -> bool:
    if not isinstance(value, str) or not value or any(ch.isspace() for ch in value):
        return False
    parsed = urlparse(value)
    return bool(parsed.scheme) and ":" in value


RUN_DETAIL_FIELDS = (
    "dependencyVersion", "status", "startedAt", "completedAt",
    "manifestSha256", "commandResults", "cleanup",
)
EXPERIMENT_DETAIL_FIELDS = ("baselineVersion", "approvedAt", "commands", "limits", "isolation")


def validate_investigation(data: Any, schema: dict[str, Any]) -> None:
    """Validate against the caller-supplied canonical investigation schema."""
    Draft202012Validator.check_schema(schema)
    Draft202012Validator(schema, format_checker=_FORMAT_CHECKER).validate(data)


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


def _cleanup_failed(run: dict[str, Any]) -> bool:
    cleanup = run.get("cleanup")
    if not isinstance(cleanup, dict):
        return False
    return cleanup.get("workspace") == "cleanup_failed" or cleanup.get("container") == "cleanup_failed"


def _exited_zero(result: dict[str, Any]) -> bool:
    code = result.get("exitCode")
    return (result.get("status") == "exited" and isinstance(code, int)
            and not isinstance(code, bool) and code == 0)


def classify_experiment(experiment: dict[str, Any]) -> str | None:
    """Return the canonical finding status implied by a detailed experiment."""
    if not isinstance(experiment, dict) or "planDigest" not in experiment:
        return None
    baseline = experiment.get("baseline")
    modified = experiment.get("modified")
    if not isinstance(baseline, dict) or not isinstance(modified, dict):
        return None
    statuses = (baseline.get("status"), modified.get("status"))
    if "isolation_failed" in statuses:
        return "environment_unavailable"
    if not all(isinstance(run, dict) and all(k in run for k in RUN_DETAIL_FIELDS)
               for run in (baseline, modified)):
        return None
    if _cleanup_failed(baseline) or _cleanup_failed(modified):
        return "inconclusive"
    if baseline["status"] != "passed":
        return "inconclusive"
    if modified["status"] == "passed":
        return "verified_compatible"
    if modified["status"] == "failed":
        results = modified.get("commandResults")
        if not isinstance(results, list) or not results:
            return "inconclusive"
        phase = results[-1].get("phase") if isinstance(results[-1], dict) else None
        return {
            "install": "installation_failed",
            "build": "build_failed",
            "test": "tests_failed",
            "compatibility": "verified_incompatible",
        }.get(phase, "inconclusive")
    return "inconclusive"


def _status_outcome_valid(status: Any, outcome: Any) -> bool:
    if status == "passed":
        return outcome == "passed"
    if status == "failed":
        return outcome == "failed"
    if status in ("timed_out", "cancelled", "isolation_failed", "infrastructure_failed", "not_run"):
        return outcome == "unavailable"
    return False


def _results_consistent(experiment: dict[str, Any], run: dict[str, Any], status: Any) -> bool:
    commands = experiment.get("commands")
    results = run.get("commandResults")
    if not isinstance(commands, list) or not isinstance(results, list):
        return False
    if len(results) > len(commands):
        return False
    for index, result in enumerate(results):
        command = commands[index]
        if not isinstance(result, dict) or not isinstance(command, dict):
            return False
        if (result.get("id") != command.get("id") or result.get("phase") != command.get("phase")
                or result.get("argv") != command.get("argv")):
            return False
    prior_ok = all(isinstance(r, dict) and _exited_zero(r) for r in results[:-1])
    last = results[-1] if results else None
    if status == "passed":
        return len(results) == len(commands) and all(
            isinstance(r, dict) and _exited_zero(r) for r in results
        )
    if status == "failed":
        code = last.get("exitCode") if isinstance(last, dict) else None
        return (bool(results) and prior_ok and isinstance(last, dict)
                and last.get("status") == "exited" and isinstance(code, int)
                and not isinstance(code, bool) and code != 0)
    if status in ("timed_out", "cancelled"):
        if not results:
            return status == "cancelled"
        return prior_ok and isinstance(last, dict) and last.get("status") == status
    if status == "infrastructure_failed":
        return not results or (prior_ok and isinstance(last, dict)
                               and last.get("status") == "infrastructure_failed")
    if status in ("isolation_failed", "not_run"):
        return not results
    return False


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
        if "planDigest" in experiment:
            detailed = all(k in experiment for k in EXPERIMENT_DETAIL_FIELDS)
            if detailed:
                for role in ("baseline", "modified"):
                    run = experiment.get(role)
                    if not isinstance(run, dict) or not all(k in run for k in RUN_DETAIL_FIELDS):
                        detailed = False
            if not detailed:
                errors.append("Incomplete experiment record: " + experiment["id"])
                continue
            baseline = experiment["baseline"]
            modified = experiment["modified"]
            if experiment["baselineVersion"] == experiment["targetVersion"]:
                errors.append("Experiment versions must differ: " + experiment["id"])
            if baseline["dependencyVersion"] != experiment["baselineVersion"]:
                errors.append("Experiment baseline version mismatch: " + experiment["id"])
            if modified["dependencyVersion"] != experiment["targetVersion"]:
                errors.append("Experiment candidate version mismatch: " + experiment["id"])
            for role, run in (("baseline", baseline), ("modified", modified)):
                if not _status_outcome_valid(run.get("status"), run.get("outcome")):
                    errors.append(f"Invalid experiment run status: {experiment['id']}/{role}")
                if not _results_consistent(experiment, run, run.get("status")):
                    errors.append(f"Invalid experiment command results: {experiment['id']}/{role}")
    for finding in data["findings"]:
        if finding.get("snapshotId"):
            check(finding["snapshotId"] in snapshots,
                  "Unknown finding snapshot: " + finding["snapshotId"])
        verified = finding["status"] in ("verified_compatible", "verified_incompatible")
        if not verified and finding["method"] != "local_experiment":
            continue
        experiment = experiments.get(finding.get("experimentId", ""))
        if experiment is None:
            errors.append(("Invalid verified experiment: " if verified
                           else "Unknown experiment: ") + finding["id"])
            continue
        if "planDigest" not in experiment:
            errors.append(("Invalid verified experiment: " if verified
                           else "Incomplete experiment record: ") + finding["id"])
            continue
        mismatch = (
            experiment.get("snapshotId") != finding.get("snapshotId")
            or experiment.get("targetVersion") != finding["release"]
        )
        if mismatch:
            errors.append("Finding does not match its experiment: " + finding["id"])
        if (experiment["baseline"].get("evidenceId") not in finding["evidenceIds"]
                or experiment["modified"].get("evidenceId") not in finding["evidenceIds"]):
            errors.append("Finding omits experiment evidence: " + finding["id"])
        expected = classify_experiment(experiment)
        if expected != finding["status"]:
            if verified:
                errors.append("Invalid verified experiment: " + finding["id"])
            elif expected is not None:
                errors.append("Finding status does not match experiment evidence: " + finding["id"])
    return errors
