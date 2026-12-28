import json
from pathlib import Path

import pytest
from jsonschema import ValidationError

from dependencywitness.contracts import (
    check_evidence_references,
    check_historical_references,
    validate_investigation,
)

ROOT = Path(__file__).resolve().parents[2] / 'packages' / 'contracts'


def read(relative: str):
    return json.loads((ROOT / relative).read_text(encoding='utf-8'))


def test_shared_fixtures():
    schema = read('schemas/investigation-v1.json')
    validate_investigation(read('fixtures/valid-empty.json'), schema)
    with pytest.raises(ValidationError):
        validate_investigation(read('fixtures/invalid-version.json'), schema)


def test_dangling_evidence():
    data = {'evidence': [], 'findings': [{'id': 'f', 'evidenceIds': ['missing']}]}
    assert check_evidence_references(data) == ['Unknown evidence ID: missing']


def test_historical_references():
    data = read('fixtures/semantic-reference-case.json')
    assert check_historical_references(data) == []
    data['experiments'][0]['baseline']['outcome'] = 'failed'
    data['repositories'] = []
    assert check_historical_references(data) == [
        'Unknown repository: repo', 'Invalid verified experiment: f'
    ]
