import { checkHistoricalReferences, validateInvestigation } from './contracts';
import { registryUrl, type PackageMetadata, type Release } from './registry';
import { manifestPath, parseRepository } from './github';
import type {
  DeclarationRow,
  MatrixEvidence,
  MatrixStatus,
} from './compatibility';

export const investigationMaxBytes = 2 * 1024 * 1024;
type References = Parameters<typeof checkHistoricalReferences>[0];

export interface Investigation extends References {
  schemaVersion: '1.0.0';
  id: string;
  createdAt: string;
  package: { ecosystem: 'npm'; name: string };
  evidence: {
    id: string;
    sourceUrl: string;
    retrievedAt: string;
    commitSha?: string;
    path?: string;
    sha256?: string;
  }[];
  releases?: { version: string; publishedAt: string; evidenceId: string }[];
  repositories?: { id: string; owner: string; name: string; url: string }[];
  snapshots?: {
    id: string;
    repositoryId: string;
    commitSha: string;
    committedAt: string;
    manifestPath: string;
    evidenceId: string;
    declarations: { name: string; range: string; category: string }[];
  }[];
  findings: (References['findings'][number] & {
    repository: string;
    method: string;
    limitations: string[];
  })[];
}

type Cell = {
  declaration: DeclarationRow;
  release: Release;
  status: MatrixStatus;
};

function safeSource(source: string) {
  const url = new URL(source);
  // Local engine evidence is permitted as plain text. Remote links are HTTPS.
  if (
    !['https:', 'file:'].includes(url.protocol) ||
    url.username ||
    url.password ||
    url.hash
  )
    return false;
  if (!url.search) return true;
  return (
    url.origin === 'https://api.github.com' &&
    /^\/repos\/[^/]+\/[^/]+\/contents\/.+/.test(url.pathname) &&
    /^\?ref=[a-f0-9]{40}$/.test(url.search)
  );
}

export function verifyInvestigation(input: unknown): Investigation {
  if (!validateInvestigation(input))
    throw new Error(
      'Invalid investigation or unsupported schema version. Expected version 1.0.0.',
    );
  const data = input as unknown as Investigation;
  registryUrl(data.package.name);
  const references = checkHistoricalReferences(data);
  if (references.length) throw new Error(references[0]);
  if (
    data.evidence.some((item) => !safeSource(item.sourceUrl)) ||
    data.repositories?.some((repository) => !safeSource(repository.url))
  ) {
    throw new Error(
      'Investigation contains an unsupported or credential-bearing source URL.',
    );
  }
  const evidence = new Map(data.evidence.map((item) => [item.id, item]));
  for (const snapshot of data.snapshots ?? []) {
    const source = evidence.get(snapshot.evidenceId)!;
    if (
      (source.commitSha && source.commitSha !== snapshot.commitSha) ||
      (source.path && source.path !== snapshot.manifestPath)
    ) {
      throw new Error('Manifest snapshot does not match its source evidence.');
    }
  }
  return data;
}

export function serializeInvestigation(input: Investigation): string {
  const text = JSON.stringify(verifyInvestigation(input), null, 2);
  if (new TextEncoder().encode(text).byteLength > investigationMaxBytes) {
    throw new Error(
      'Investigation exceeds the 2 MiB export limit. Narrow the matrix filters.',
    );
  }
  return text;
}

export async function importInvestigation(file: Blob): Promise<Investigation> {
  if (file.size > investigationMaxBytes)
    throw new Error('Investigation exceeds the 2 MiB import limit.');
  let value: unknown;
  try {
    value = JSON.parse(await file.text());
  } catch {
    throw new Error('Investigation file is not valid JSON.');
  }
  return verifyInvestigation(value);
}

export function buildInvestigation(
  metadata: PackageMetadata,
  cells: Cell[],
  inputs: MatrixEvidence[],
): Investigation {
  const registryId = 'registry';
  const evidence: Investigation['evidence'] = [
    {
      id: registryId,
      sourceUrl: metadata.sourceUrl,
      retrievedAt: metadata.retrievedAt,
    },
  ];
  const repositories = new Map<
    string,
    NonNullable<Investigation['repositories']>[number]
  >();
  const snapshots = new Map<
    string,
    NonNullable<Investigation['snapshots']>[number]
  >();
  const snapshotKey = (entry: MatrixEvidence) =>
    [entry.repository, entry.path, entry.sha].join(':');
  for (const entry of inputs) {
    const repository = parseRepository(entry.repository);
    const repositoryId = repository.owner + '/' + repository.name;
    if (!repositories.has(repositoryId))
      repositories.set(repositoryId, {
        id: repositoryId,
        ...repository,
        url: 'https://github.com/' + repositoryId,
      });
    const source = entry.snapshot;
    if (!source) continue;
    manifestPath(source.path);
    const id = snapshotKey(entry);
    const evidenceId = 'manifest:' + id;
    evidence.push({
      id: evidenceId,
      sourceUrl: source.sourceUrl,
      retrievedAt: source.retrievedAt,
      commitSha: source.sha,
      path: source.path,
      sha256: source.contentHash,
    });
    snapshots.set(id, {
      id,
      repositoryId,
      commitSha: source.sha,
      committedAt: source.committedAt,
      manifestPath: source.path,
      evidenceId,
      declarations: Object.entries(source.declarations).flatMap(
        ([key, range]) => {
          const separator = key.indexOf(':');
          const name = key.slice(separator + 1);
          if (name !== metadata.name || range.length > 4096) return [];
          // The v1 contract requires a nonempty range. '*' preserves npm's empty-range semantics.
          return [
            { name, range: range || '*', category: key.slice(0, separator) },
          ];
        },
      ),
    });
  }
  const releaseMap = new Map(
    cells.map(({ release }) => [release.version, release]),
  );
  if (cells.length > 3000)
    throw new Error(
      'This selection exceeds 3,000 findings. Narrow the matrix filters before saving.',
    );
  const findings: Investigation['findings'] = cells.map(
    ({ declaration, release, status }, index) => {
      const snapshot = snapshots.get(snapshotKey(declaration));
      const limitation = {
        satisfies: '',
        outside: '',
        invalidVersion: 'Invalid npm release version.',
        unsupported: 'Unsupported npm declaration range.',
        absent: 'Package not declared in this manifest.',
        missing:
          declaration.issue ??
          'Manifest unavailable at ' +
            declaration.sha +
            ' (' +
            declaration.path +
            ').',
      }[status];
      return {
        id: 'finding-' + (index + 1),
        repository: declaration.repository,
        release: release.version,
        status:
          status === 'satisfies'
            ? 'declared_compatible'
            : status === 'outside'
              ? 'declared_incompatible'
              : 'inconclusive',
        method:
          status === 'satisfies' || status === 'outside'
            ? 'manifest_range'
            : 'none',
        evidenceIds: snapshot
          ? [registryId, snapshot.evidenceId]
          : [registryId],
        limitations: [
          ...(declaration.category
            ? ['Declaration category: ' + declaration.category]
            : []),
          ...(limitation ? [limitation] : []),
          ...(!snapshot
            ? [
                'Commit: ' +
                  declaration.sha +
                  ' · Path: ' +
                  declaration.path +
                  ' · UTC: ' +
                  declaration.committedAt,
              ]
            : []),
          ...(!release.publishedAt
            ? ['Release publication time unavailable.']
            : []),
        ],
        ...(snapshot ? { snapshotId: snapshot.id } : {}),
      };
    },
  );
  const data: Investigation = {
    schemaVersion: '1.0.0',
    id: crypto.randomUUID(),
    createdAt: new Date().toISOString(),
    package: { ecosystem: 'npm', name: metadata.name },
    evidence,
    findings,
    releases: Array.from(releaseMap.values()).flatMap((release) =>
      release.publishedAt
        ? [
            {
              version: release.version,
              publishedAt: release.publishedAt,
              evidenceId: registryId,
            },
          ]
        : [],
    ),
    repositories: [...repositories.values()],
    snapshots: [...snapshots.values()],
  };
  serializeInvestigation(data);
  return data;
}
