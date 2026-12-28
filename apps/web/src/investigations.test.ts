import { expect, test } from 'vitest';
import {
  buildInvestigation,
  importInvestigation,
  investigationMaxBytes,
  serializeInvestigation,
  verifyInvestigation,
} from './investigations';
import type { ManifestSnapshot } from './github';
import validExperiment from '../../../packages/contracts/fixtures/valid-experiment.json';

const release = { version: '4.18.2', publishedAt: '2024-01-02T00:00:00Z' };
const metadata = {
  name: 'express',
  description: '',
  latest: release.version,
  releases: [release],
  sourceUrl: 'https://registry.npmjs.org/express',
  retrievedAt: '2026-01-02T00:00:00Z',
};
const snapshot: ManifestSnapshot = {
  repository: 'example/project',
  path: 'package.json',
  sha: 'a'.repeat(40),
  committedAt: '2025-01-02T00:00:00Z',
  retrievedAt: '2026-01-02T00:00:00Z',
  sourceUrl:
    'https://api.github.com/repos/example/project/contents/package.json?ref=' +
    'a'.repeat(40),
  contentHash: 'b'.repeat(64),
  declarations: {
    'dependencies:express': '^4.18.0',
    'dependencies:other': '1.0.0',
  },
};
const source = { ...snapshot, snapshot };
const create = () =>
  buildInvestigation(
    metadata,
    [
      {
        declaration: {
          ...source,
          category: 'dependencies',
          range: '^4.18.0',
          id: 'row',
        },
        release,
        status: 'satisfies',
      },
    ],
    [source],
  );

test('round-trips a schema-valid filtered investigation with provenance', async () => {
  const data = create();
  expect(data.findings[0]).toMatchObject({
    status: 'declared_compatible',
    method: 'manifest_range',
  });
  expect(data.snapshots?.[0]?.declarations).toEqual([
    { name: 'express', range: '^4.18.0', category: 'dependencies' },
  ]);
  expect(data.evidence[1]).toMatchObject({
    sha256: snapshot.contentHash,
    sourceUrl: snapshot.sourceUrl,
  });
  await expect(
    importInvestigation(new Blob([serializeInvestigation(data)])),
  ).resolves.toEqual(data);
});

test('rejects invalid, oversized and unsupported investigation files', async () => {
  await expect(importInvestigation(new Blob(['bad json']))).rejects.toThrow(
    'valid JSON',
  );
  await expect(
    importInvestigation(new Blob([' '.repeat(investigationMaxBytes + 1)])),
  ).rejects.toThrow('2 MiB');
  await expect(
    importInvestigation(
      new Blob([JSON.stringify({ ...create(), schemaVersion: '2.0.0' })]),
    ),
  ).rejects.toThrow('unsupported schema version');
});

test('rejects dangling and inconsistent references and sensitive source URLs', () => {
  const data = create();
  expect(() =>
    verifyInvestigation({ ...data, evidence: data.evidence.slice(0, 1) }),
  ).toThrow('Unknown evidence');
  const manifest = data.evidence[1]!;
  expect(() =>
    verifyInvestigation({
      ...data,
      evidence: [data.evidence[0], { ...manifest, path: 'other/package.json' }],
    }),
  ).toThrow('does not match');
  expect(() =>
    verifyInvestigation({
      ...data,
      evidence: [
        data.evidence[0],
        { ...manifest, sourceUrl: 'https://example.com/?token=x' },
      ],
    }),
  ).toThrow('credential-bearing');
});

test('imports a portable local experiment investigation with its evidence', async () => {
  const verified = verifyInvestigation(validExperiment);
  expect(verified.findings[0]?.status).toBe('verified_compatible');
  expect(verified.experiments?.[0]?.id).toBe(
    (validExperiment.experiments[0] as { id: string }).id,
  );
  await expect(
    importInvestigation(new Blob([JSON.stringify(validExperiment)])),
  ).resolves.toEqual(verified);
});
