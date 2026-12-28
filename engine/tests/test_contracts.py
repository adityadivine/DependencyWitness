import json
from pathlib import Path

import pytest
from jsonschema import ValidationError

from dependencywitness.contracts import validate_investigation

ROOT = Path(__file__).resolve().parents[2] / 'packages' / 'contracts'


def read(relative: str):
    return json.loads((ROOT / relative).read_text(encoding='utf-8'))


def test_shared_fixtures():
    schema = read('schemas/investigation-v1.json')
    validate_investigation(read('fixtures/valid-empty.json'), schema)
    with pytest.raises(ValidationError):
        validate_investigation(read('fixtures/invalid-version.json'), schema)
