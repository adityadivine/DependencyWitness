import { expect, test } from 'vitest';
import { validateInvestigation, checkEvidenceReferences, checkHistoricalReferences } from './contracts';
import valid from '../../../packages/contracts/fixtures/valid-empty.json';
import invalid from '../../../packages/contracts/fixtures/invalid-version.json';

test('accepts the shared valid fixture', () => expect(validateInvestigation(valid)).toBe(true));
test('rejects unsupported versions', () => expect(validateInvestigation(invalid)).toBe(false));
test('rejects verified findings without experimental evidence', () => {
  expect(validateInvestigation({ ...valid, findings: [{ id: 'f', repository: 'example/repo', release: '1.0.0', status: 'verified_compatible', method: 'manifest_range', evidenceIds: [], limitations: [] }] })).toBe(false);
});

test('detects dangling evidence references', () => {
  expect(checkEvidenceReferences({ evidence: [], findings: [{ id: 'f', evidenceIds: ['missing'] }] })).toEqual(['Unknown evidence ID: missing']);
});

import historical from '../../../packages/contracts/fixtures/semantic-reference-case.json';

test('accepts consistent historical references', () => expect(checkHistoricalReferences(historical)).toEqual([]));
test('rejects failed baseline and missing repository', () => {
  const data = structuredClone(historical);
  data.experiments[0]!.baseline.outcome = 'failed';
  data.repositories = [];
  expect(checkHistoricalReferences(data)).toEqual(['Unknown repository: repo', 'Invalid verified experiment: f']);
});
