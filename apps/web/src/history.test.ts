import { expect, test } from 'vitest';
import { compareSnapshots } from './history';
import type { ManifestSnapshot } from './github';
const snapshot = (
  sha: string,
  declarations: Record<string, string>,
): ManifestSnapshot => ({
  sha,
  repository: 'owner/repo',
  contentHash: 'hash',
  committedAt: '2026-01-01T00:00:00Z',
  path: 'package.json',
  sourceUrl: 'https://api.github.com',
  retrievedAt: '2026-01-01T00:00:00Z',
  declarations,
});
test('detects observed changes with commit evidence', () => {
  const a = snapshot('a', { 'dependencies:express': '^4.0.0' }),
    b = snapshot('b', { 'dependencies:express': '^5.0.0' });
  expect(compareSnapshots(a, b, 'express')).toEqual([
    {
      kind: 'range_changed',
      category: 'dependencies',
      before: '^4.0.0',
      after: '^5.0.0',
      fromSha: 'a',
      toSha: 'b',
    },
  ]);
  expect(compareSnapshots(a, snapshot('c', {}), 'express')[0]?.kind).toBe(
    'removed',
  );
  expect(compareSnapshots(snapshot('c', {}), a, 'express')[0]?.kind).toBe(
    'added',
  );
  expect(
    compareSnapshots(
      a,
      snapshot('d', { 'devDependencies:express': '^4.0.0' }),
      'express',
    )[0]?.kind,
  ).toBe('category_changed');
  expect(compareSnapshots(a, a, 'express')).toEqual([]);
});
