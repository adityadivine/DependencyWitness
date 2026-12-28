import { expect, test } from 'vitest';
import { validateInvestigation, checkEvidenceReferences, checkHistoricalReferences, classifyExperiment } from './contracts';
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
import validExperiment from '../../../packages/contracts/fixtures/valid-experiment.json';

test('accepts consistent historical references', () => expect(checkHistoricalReferences(historical)).toEqual([]));
test('rejects failed baseline and missing repository', () => {
  const data = structuredClone(historical);
  data.experiments[0]!.baseline.outcome = 'failed';
  data.experiments[0]!.baseline.status = 'failed';
  data.experiments[0]!.baseline.commandResults![0]!.exitCode = 1;
  data.repositories = [];
  expect(checkHistoricalReferences(data)).toEqual(['Unknown repository: repo', 'Invalid verified experiment: f']);
});

test('classifies candidate failures by approved command phase', () => {
  for (const [phase, status] of [
    ['install', 'installation_failed'],
    ['build', 'build_failed'],
    ['test', 'tests_failed'],
    ['compatibility', 'verified_incompatible'],
  ] as const) {
    const data = structuredClone(historical);
    const experiment = data.experiments[0]!;
    experiment.commands![0]!.phase = phase;
    experiment.baseline.commandResults![0]!.phase = phase;
    const result = experiment.modified.commandResults![0]!;
    result.phase = phase;
    result.exitCode = 1;
    experiment.modified.status = 'failed';
    experiment.modified.outcome = 'failed';
    data.findings[0]!.status = status;
    expect(classifyExperiment(experiment)).toBe(status);
    expect(checkHistoricalReferences(data)).toEqual([]);
  }
});

test('failed baseline never yields a verified classification', () => {
  const data = structuredClone(historical);
  const experiment = data.experiments[0]!;
  experiment.baseline.status = 'failed';
  experiment.baseline.outcome = 'failed';
  experiment.baseline.commandResults![0]!.exitCode = 1;
  expect(classifyExperiment(experiment)).toBe('inconclusive');
  data.findings[0]!.status = 'verified_incompatible';
  expect(checkHistoricalReferences(data)).toContain('Invalid verified experiment: f');
});

test('cleanup failure and isolation failure map conservatively', () => {
  const cleanup = structuredClone(historical);
  cleanup.experiments[0]!.modified.cleanup!.container = 'cleanup_failed';
  expect(classifyExperiment(cleanup.experiments[0]!)).toBe('inconclusive');
  const isolation = structuredClone(historical);
  isolation.experiments[0]!.baseline.status = 'isolation_failed';
  isolation.experiments[0]!.baseline.outcome = 'unavailable';
  isolation.experiments[0]!.baseline.commandResults = [];
  expect(classifyExperiment(isolation.experiments[0]!)).toBe('environment_unavailable');
});

test('accepts the shared complete experiment fixture in both validators', () => {
  expect(validateInvestigation(validExperiment)).toBe(true);
  expect(checkHistoricalReferences(validExperiment as never)).toEqual([]);
});

test('rejects unsafe experiment isolation records', () => {
  const broken = structuredClone(validExperiment);
  (broken.experiments[0] as { isolation: { network: string } }).isolation.network = 'bridge';
  expect(validateInvestigation(broken)).toBe(false);
});
