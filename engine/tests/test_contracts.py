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
    data['experiments'][0]['baseline']['status'] = 'failed'
    data['experiments'][0]['baseline']['commandResults'][0]['exitCode'] = 1
    data['repositories'] = []
    assert check_historical_references(data) == [
        'Unknown repository: repo', 'Invalid verified experiment: f'
    ]


def test_valid_experiment_fixture_is_structurally_and_semantically_valid():
    schema = read('schemas/investigation-v1.json')
    data = read('fixtures/valid-experiment.json')
    validate_investigation(data, schema)
    assert check_historical_references(data) == []
    assert data['findings'][0]['status'] == 'verified_compatible'
    experiment = data['experiments'][0]
    assert experiment['baseline']['cleanup']['workspace'] == 'verified_absent'
    assert experiment['modified']['dependencyVersion'] == '2.0.0'


def test_experiment_schema_rejects_unsafe_or_incomplete_records():
    schema = read('schemas/investigation-v1.json')
    data = read('fixtures/valid-experiment.json')
    broken = json.loads(json.dumps(data))
    broken['experiments'][0]['isolation']['network'] = 'bridge'
    with pytest.raises(ValidationError):
        validate_investigation(broken, schema)
    broken = json.loads(json.dumps(data))
    del broken['experiments'][0]['commands']
    with pytest.raises(ValidationError):
        validate_investigation(broken, schema)
    broken = json.loads(json.dumps(data))
    broken['experiments'][0]['baseline']['commandResults'][0]['status'] = 'invented'
    with pytest.raises(ValidationError):
        validate_investigation(broken, schema)


def test_format_checker_rejects_invalid_datetime_and_uri():
    schema = read('schemas/investigation-v1.json')
    data = read('fixtures/valid-experiment.json')
    bad_dt = json.loads(json.dumps(data))
    bad_dt['createdAt'] = 'not-a-timestamp'
    with pytest.raises(ValidationError):
        validate_investigation(bad_dt, schema)
    bad_uri = json.loads(json.dumps(data))
    bad_uri['evidence'][0]['sourceUrl'] = 'not a uri'
    with pytest.raises(ValidationError):
        validate_investigation(bad_uri, schema)
