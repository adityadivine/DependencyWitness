import { expect, test } from 'vitest';
import {
  buildCompatibilityCsv,
  evaluateDeclaration,
  parseRelease,
  type DeclarationRow,
} from './compatibility';
import type { ManifestSnapshot } from './github';

const snapshot: ManifestSnapshot = {
  repository: 'example/project',
  path: 'package.json',
  sha: 'a'.repeat(40),
  committedAt: '2025-01-02T00:00:00Z',
  retrievedAt: '2025-02-01T00:00:00Z',
  sourceUrl:
    'https://api.github.com/repos/example/project/contents/package.json?ref=' +
    'a'.repeat(40),
  contentHash: 'b'.repeat(64),
  declarations: { 'dependencies:express': '^4.18.0' },
};
const row: DeclarationRow = {
  ...snapshot,
  id: 'row',
  category: 'dependencies',
  snapshot,
  range: '^4.18.0',
};

test.each([
  [
    '^4.18.0',
    ['4.18.2', '5.0.0', '4.19.0-beta.1'],
    ['satisfies', 'outside', 'outside'],
  ],
  [
    '^4.18.0 || ~5.1.2',
    ['4.99.0', '5.1.9', '5.2.0'],
    ['satisfies', 'satisfies', 'outside'],
  ],
  ['^0.2.3', ['0.2.9', '0.3.0'], ['satisfies', 'outside']],
  [
    '>=5.0.0-beta.1 <5.1.0',
    ['5.0.0-beta.2', '5.0.1-beta.2', '5.0.0+build'],
    ['satisfies', 'outside', 'satisfies'],
  ],
  ['1.2 - 2.3', ['2.3.99', '2.4.0'], ['satisfies', 'outside']],
  ['', ['4.0.0', '4.0.0-alpha'], ['satisfies', 'outside']],
  ['latest', ['4.18.2'], ['unsupported']],
  ['workspace:*', ['4.18.2'], ['unsupported']],
  ['npm:other@^4', ['4.18.2'], ['unsupported']],
  ['file:../local', ['4.18.2'], ['unsupported']],
  ['github:owner/name#tag', ['4.18.2'], ['unsupported']],
  ['^4', ['not-a-version'], ['invalidVersion']],
])('applies npm range semantics for %j', (range, releases, expected) => {
  expect(
    evaluateDeclaration({ ...row, range }, releases.map(parseRelease)),
  ).toEqual(expected);
});

test('distinguishes absent declarations and unavailable evidence', () => {
  const versions = [parseRelease('4.18.2')];
  expect(evaluateDeclaration({ ...row, range: undefined }, versions)).toEqual([
    'absent',
  ]);
  expect(
    evaluateDeclaration(
      { ...row, snapshot: undefined, range: undefined },
      versions,
    ),
  ).toEqual(['missing']);
});

test('exports escaped CSV cells and both evidence sources', () => {
  const release = { version: '4.18.2', publishedAt: '2024-01-02T00:00:00Z' };
  const csv = buildCompatibilityCsv(
    {
      name: '@scope/pkg',
      description: '',
      latest: release.version,
      releases: [release],
      sourceUrl: 'https://registry.npmjs.org/%40scope%2Fpkg',
      retrievedAt: '2025-01-02T00:00:00Z',
    },
    [
      {
        declaration: { ...row, range: ' =a,"value"\nnext' },
        release,
        status: 'unsupported',
      },
    ],
  );
  expect(csv).toContain(`"'@scope/pkg"`);
  expect(csv).toContain(`"' =a,""value""\nnext"`);
  expect(csv).toContain('"' + snapshot.contentHash + '"');
  expect(csv).toContain('"' + snapshot.sourceUrl + '"');
  expect(csv).toContain('"https://registry.npmjs.org/%40scope%2Fpkg"');
  expect(csv.endsWith('\r\n')).toBe(true);
});
