from typing import Any

from jsonschema import Draft202012Validator, FormatChecker


def validate_investigation(data: Any, schema: dict[str, Any]) -> None:
    """Validate against the caller-supplied canonical investigation schema."""
    Draft202012Validator.check_schema(schema)
    Draft202012Validator(schema, format_checker=FormatChecker()).validate(data)
