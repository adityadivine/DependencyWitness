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
