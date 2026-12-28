import { Range, SemVer } from 'semver';
import type { ManifestSnapshot } from './github';
import type { PackageMetadata, Release } from './registry';

export interface MatrixEvidence {
  repository: string;
  path: string;
  sha: string;
  committedAt: string;
  snapshot?: ManifestSnapshot;
  issue?: string;
}

export interface DeclarationRow extends MatrixEvidence {
  id: string;
  category: string;
  range?: string;
}

export const statusLabels = {
  satisfies: 'Satisfies',
  outside: 'Outside range',
  unsupported: 'Unsupported range',
  invalidVersion: 'Invalid release',
  absent: 'Undeclared',
  missing: 'Evidence gap',
} as const;

export type MatrixStatus = keyof typeof statusLabels;

export function parseRelease(version: string): SemVer | null {
  try {
    return new SemVer(version);
  } catch {
    return null;
  }
}

export function evaluateDeclaration(
  row: DeclarationRow,
  releases: (SemVer | null)[],
): MatrixStatus[] {
  if (!row.snapshot) return releases.map(() => 'missing');
  if (row.range === undefined) return releases.map(() => 'absent');

  let range: Range;
  try {
    if (row.range.length > 2048) return releases.map(() => 'unsupported');
    range = new Range(row.range);
  } catch {
    return releases.map(() => 'unsupported');
  }

  return releases.map((version) => {
    if (!version) return 'invalidVersion';
    return range.test(version) ? 'satisfies' : 'outside';
  });
}

export function buildCompatibilityCsv(
  metadata: PackageMetadata,
  rows: {
    declaration: DeclarationRow;
    release: Release;
    status: MatrixStatus;
  }[],
) {
  const header = [
    'package',
    'release',
    'published_at',
    'status',
    'repository',
    'manifest_path',
    'commit_sha',
    'committed_at',
    'category',
    'declared_range',
    'evidence_issue',
    'manifest_source',
    'manifest_retrieved_at',
    'manifest_sha256',
    'registry_source',
    'registry_retrieved_at',
  ];
  const escape = (value: string) => {
    const cell = /^[\t\r\n]|^[\s\u200b\ufeff]*[=+\-@]/u.test(value)
      ? "'" + value
      : value;
    return '"' + cell.replaceAll('"', '""') + '"';
  };
  const records = rows.map(({ declaration, release, status }) => [
    metadata.name,
    release.version,
    release.publishedAt ?? '',
    statusLabels[status],
    declaration.repository,
    declaration.path,
    declaration.sha,
    declaration.committedAt,
    declaration.category,
    declaration.range ?? '',
    declaration.issue ?? '',
    declaration.snapshot?.sourceUrl ?? '',
    declaration.snapshot?.retrievedAt ?? '',
    declaration.snapshot?.contentHash ?? '',
    metadata.sourceUrl,
    metadata.retrievedAt,
  ]);
  return (
    [header, ...records]
      .map((record) => record.map(escape).join(','))
      .join('\r\n') + '\r\n'
  );
}
