import { expect, test } from 'vitest';
import { buildCompatibilityCsv } from './compatibility';
import {
  importInvestigation,
  investigationMaxBytes,
  verifyInvestigation,
} from './investigations';

function validArtifact(overrides: Record<string, unknown> = {}) {
  return {
    schemaVersion: '1.0.0',
    id: 'sec-test',
    createdAt: '2026-01-01T00:00:00Z',
    package: { ecosystem: 'npm', name: 'example-pkg' },
    evidence: [
      {
        id: 'ev-1',
        sourceUrl: 'https://registry.npmjs.org/example-pkg',
        retrievedAt: '2026-01-01T00:00:00Z',
      },
    ],
    findings: [],
    ...overrides,
  };
}

test('rejects unsupported schema versions', () => {
  expect(() =>
    verifyInvestigation(validArtifact({ schemaVersion: '2.0.0' })),
  ).toThrow('unsupported schema version');
});

test('rejects oversized investigation imports above 2 MiB', async () => {
  const oversized = new Blob(['a'.repeat(investigationMaxBytes + 1)], {
    type: 'application/json',
  });
  await expect(importInvestigation(oversized)).rejects.toThrow(
    '2 MiB import limit',
  );
});

test('rejects malformed JSON imports cleanly', async () => {
  const bad = new Blob(['{not-json'], { type: 'application/json' });
  await expect(importInvestigation(bad)).rejects.toThrow('not valid JSON');
});

test('rejects credential-bearing and non-HTTPS/file source URLs', () => {
  expect(() =>
    verifyInvestigation(
      validArtifact({
        evidence: [
          {
            id: 'ev-1',
            sourceUrl: 'https://user:secret@example.invalid/pkg',
            retrievedAt: '2026-01-01T00:00:00Z',
          },
        ],
      }),
    ),
  ).toThrow('credential-bearing');

  expect(() =>
    verifyInvestigation(
      validArtifact({
        evidence: [
          {
            id: 'ev-1',
            sourceUrl: 'javascript:alert(1)',
            retrievedAt: '2026-01-01T00:00:00Z',
          },
        ],
      }),
    ),
  ).toThrow('unsupported or credential-bearing');

  expect(() =>
    verifyInvestigation(
      validArtifact({
        evidence: [
          {
            id: 'ev-1',
            sourceUrl:
              'https://evil.example/repos/a/b/contents/package.json?ref=' +
              'a'.repeat(40),
            retrievedAt: '2026-01-01T00:00:00Z',
          },
        ],
      }),
    ),
  ).toThrow('unsupported or credential-bearing');
});

test('rejects snapshot metadata mismatch against its source evidence', () => {
  expect(() =>
    verifyInvestigation(
      validArtifact({
        repositories: [
          {
            id: 'org/repo',
            owner: 'org',
            name: 'repo',
            url: 'https://example.invalid/repo',
          },
        ],
        evidence: [
          {
            id: 'ev-1',
            sourceUrl: 'https://example.invalid/manifest',
            retrievedAt: '2026-01-01T00:00:00Z',
            commitSha: 'a'.repeat(40),
            path: 'package.json',
          },
        ],
        snapshots: [
          {
            id: 'snap-1',
            repositoryId: 'org/repo',
            commitSha: 'b'.repeat(40),
            committedAt: '2026-01-01T00:00:00Z',
            manifestPath: 'package.json',
            evidenceId: 'ev-1',
            declarations: [],
          },
        ],
      }),
    ),
  ).toThrow('does not match its source evidence');
});

test('escapes spreadsheet formula injection prefixes in CSV exports', () => {
  const csv = buildCompatibilityCsv(
    {
      name: 'example-pkg',
      description: '',
      latest: '1.0.0',
      sourceUrl: 'https://registry.npmjs.org/example-pkg',
      retrievedAt: '2026-01-01T00:00:00Z',
      releases: [],
    },
    [
      {
        declaration: {
          id: 'row-1',
          repository: '=CMD()',
          path: '+path',
          sha: 'a'.repeat(40),
          committedAt: '2026-01-01T00:00:00Z',
          category: 'dependencies',
          range: '@SUM(A1)',
          issue: '-issue',
        },
        release: { version: '1.0.0', publishedAt: '2026-01-01T00:00:00Z' },
        status: 'unsupported',
      },
    ],
  );
  expect(csv).toContain('"\'=CMD()"');
  expect(csv).toContain('"\'+path"');
  expect(csv).toContain('"\'@SUM(A1)"');
  expect(csv).toContain('"\'-issue"');
});

test('rejects HTML/script injection payloads in package names', () => {
  expect(() =>
    verifyInvestigation(
      validArtifact({
        package: { ecosystem: 'npm', name: '<script>alert(1)</script>' },
      }),
    ),
  ).toThrow();
});
