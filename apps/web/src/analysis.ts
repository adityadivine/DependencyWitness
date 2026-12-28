import type { Investigation } from './investigations';

export const MAX_GRAPH_NODES = 80;
export const MAX_GRAPH_EDGES = 160;

export interface StatusBucket {
  status: string;
  count: number;
  findingIds: string[];
  evidenceIds: string[];
}

export interface MigrationTransition {
  id: string;
  repositoryId: string;
  fromSnapshotId: string;
  toSnapshotId: string;
  fromCommitSha: string;
  toCommitSha: string;
  fromCommittedAt: string;
  toCommittedAt: string;
  changeType: 'added' | 'removed' | 'range_changed' | 'category_changed';
  category: string;
  fromCategory: string | null;
  toCategory: string | null;
  fromRange: string | null;
  toRange: string | null;
  evidenceIds: string[];
}

export interface ReleaseImpactSummary {
  release: string;
  totalFindings: number;
  declaredCompatible: number;
  declaredIncompatible: number;
  verifiedCompatible: number;
  verifiedIncompatible: number;
  inconclusive: number;
  other: number;
  uncertaintyRatio: number;
  affectedRepositories: string[];
  findingIds: string[];
  evidenceIds: string[];
}

export interface InvestigationMetrics {
  repositoriesCount: number;
  snapshotsCount: number;
  releasesCount: number;
  findingsCount: number;
  experimentsCount: number;
  evidenceCount: number;
  declaredCompatibleCount: number;
  declaredIncompatibleCount: number;
  verifiedCompatibleCount: number;
  verifiedIncompatibleCount: number;
  inconclusiveCount: number;
  environmentUnavailableCount: number;
  otherFindingsCount: number;
  evidenceGapCount: number;
  findingsWithLimitationsCount: number;
  hasVerifiedExperiments: boolean;
  statusBuckets: StatusBucket[];
  migrations: MigrationTransition[];
  releaseImpacts: ReleaseImpactSummary[];
  limitations: string[];
}

const UNCERTAIN_STATUSES = new Set([
  'inconclusive',
  'environment_unavailable',
  'evidence_gap',
  'unsupported',
  'unsupported_declaration',
  'unknown',
  'invalid_version',
]);

const INCOMPATIBLE_STATUSES = new Set([
  'declared_incompatible',
  'verified_incompatible',
  'installation_failed',
  'build_failed',
  'tests_failed',
]);

function uniqueSorted(values: Iterable<string>): string[] {
  return [...new Set(values)].sort((a, b) => a.localeCompare(b));
}

function pickDeclaration(
  snapshot: NonNullable<Investigation['snapshots']>[number],
  packageName: string,
): { range: string; category: string } | null {
  const matches = snapshot.declarations
    .filter((item) => item.name === packageName)
    .sort(
      (a, b) =>
        a.category.localeCompare(b.category) || a.range.localeCompare(b.range),
    );
  return matches[0] ?? null;
}

export function computeInvestigationMetrics(
  data: Investigation,
): InvestigationMetrics {
  const findings = data.findings ?? [];
  const snapshots = data.snapshots ?? [];
  const releases = data.releases ?? [];
  const repositories = data.repositories ?? [];
  const experiments = data.experiments ?? [];

  const buckets = new Map<string, { findingIds: string[]; evidenceIds: Set<string> }>();
  let declaredCompatibleCount = 0;
  let declaredIncompatibleCount = 0;
  let verifiedCompatibleCount = 0;
  let verifiedIncompatibleCount = 0;
  let inconclusiveCount = 0;
  let environmentUnavailableCount = 0;
  let otherFindingsCount = 0;
  let findingsWithLimitationsCount = 0;

  for (const finding of findings) {
    let bucket = buckets.get(finding.status);
    if (!bucket) {
      bucket = { findingIds: [], evidenceIds: new Set<string>() };
      buckets.set(finding.status, bucket);
    }
    bucket.findingIds.push(finding.id);
    for (const evidenceId of finding.evidenceIds) bucket.evidenceIds.add(evidenceId);
    if (finding.limitations.length > 0) findingsWithLimitationsCount += 1;

    switch (finding.status) {
      case 'declared_compatible':
        declaredCompatibleCount += 1;
        break;
      case 'declared_incompatible':
        declaredIncompatibleCount += 1;
        break;
      case 'verified_compatible':
        verifiedCompatibleCount += 1;
        break;
      case 'verified_incompatible':
        verifiedIncompatibleCount += 1;
        break;
      case 'inconclusive':
        inconclusiveCount += 1;
        break;
      case 'environment_unavailable':
        environmentUnavailableCount += 1;
        break;
      default:
        otherFindingsCount += 1;
        break;
    }
  }

  const statusBuckets: StatusBucket[] = [...buckets.entries()]
    .map(([status, entry]) => ({
      status,
      count: entry.findingIds.length,
      findingIds: uniqueSorted(entry.findingIds),
      evidenceIds: uniqueSorted(entry.evidenceIds),
    }))
    .sort((a, b) => b.count - a.count || a.status.localeCompare(b.status));

  // Migration transitions: chronological adjacent snapshots per repository.
  const byRepo = new Map<string, typeof snapshots>();
  let evidenceGapCount = 0;
  for (const snapshot of snapshots) {
    if (snapshot.declarations.length === 0) evidenceGapCount += 1;
    const list = byRepo.get(snapshot.repositoryId) ?? [];
    list.push(snapshot);
    byRepo.set(snapshot.repositoryId, list);
  }

  const migrations: MigrationTransition[] = [];
  for (const [repositoryId, repoSnapshots] of [...byRepo.entries()].sort(
    ([a], [b]) => a.localeCompare(b),
  )) {
    const ordered = [...repoSnapshots].sort(
      (a, b) =>
        Date.parse(a.committedAt) - Date.parse(b.committedAt) ||
        a.id.localeCompare(b.id),
    );
    for (let index = 1; index < ordered.length; index += 1) {
      const prev = ordered[index - 1]!;
      const next = ordered[index]!;
      const before = pickDeclaration(prev, data.package.name);
      const after = pickDeclaration(next, data.package.name);
      if (!before && !after) continue;
      if (
        before &&
        after &&
        before.range === after.range &&
        before.category === after.category
      ) {
        continue;
      }
      let changeType: MigrationTransition['changeType'];
      if (!before && after) changeType = 'added';
      else if (before && !after) changeType = 'removed';
      else if (before!.category !== after!.category && before!.range === after!.range)
        changeType = 'category_changed';
      else changeType = 'range_changed';

      migrations.push({
        id: `migration:${repositoryId}:${prev.commitSha.slice(0, 8)}:${next.commitSha.slice(0, 8)}`,
        repositoryId,
        fromSnapshotId: prev.id,
        toSnapshotId: next.id,
        fromCommitSha: prev.commitSha,
        toCommitSha: next.commitSha,
        fromCommittedAt: prev.committedAt,
        toCommittedAt: next.committedAt,
        changeType,
        category: after?.category ?? before?.category ?? 'dependencies',
        fromCategory: before?.category ?? null,
        toCategory: after?.category ?? null,
        fromRange: before?.range ?? null,
        toRange: after?.range ?? null,
        evidenceIds: uniqueSorted([prev.evidenceId, next.evidenceId]),
      });
    }
  }

  // Release impact summaries.
  const byRelease = new Map<
    string,
    {
      declaredCompatible: number;
      declaredIncompatible: number;
      verifiedCompatible: number;
      verifiedIncompatible: number;
      inconclusive: number;
      other: number;
      uncertainCount: number;
      affectedRepositories: Set<string>;
      findingIds: string[];
      evidenceIds: Set<string>;
    }
  >();

  for (const finding of findings) {
    let summary = byRelease.get(finding.release);
    if (!summary) {
      summary = {
        declaredCompatible: 0,
        declaredIncompatible: 0,
        verifiedCompatible: 0,
        verifiedIncompatible: 0,
        inconclusive: 0,
        other: 0,
        uncertainCount: 0,
        affectedRepositories: new Set<string>(),
        findingIds: [],
        evidenceIds: new Set<string>(),
      };
      byRelease.set(finding.release, summary);
    }
    summary.findingIds.push(finding.id);
    for (const evidenceId of finding.evidenceIds) summary.evidenceIds.add(evidenceId);
    if (UNCERTAIN_STATUSES.has(finding.status)) summary.uncertainCount += 1;
    if (INCOMPATIBLE_STATUSES.has(finding.status)) {
      summary.affectedRepositories.add(finding.repository);
    }
    switch (finding.status) {
      case 'declared_compatible':
        summary.declaredCompatible += 1;
        break;
      case 'declared_incompatible':
        summary.declaredIncompatible += 1;
        break;
      case 'verified_compatible':
        summary.verifiedCompatible += 1;
        break;
      case 'verified_incompatible':
        summary.verifiedIncompatible += 1;
        break;
      case 'inconclusive':
      case 'environment_unavailable':
        summary.inconclusive += 1;
        break;
      default:
        summary.other += 1;
        break;
    }
  }

  const releaseImpacts: ReleaseImpactSummary[] = [...byRelease.entries()]
    .map(([release, entry]) => ({
      release,
      totalFindings: entry.findingIds.length,
      declaredCompatible: entry.declaredCompatible,
      declaredIncompatible: entry.declaredIncompatible,
      verifiedCompatible: entry.verifiedCompatible,
      verifiedIncompatible: entry.verifiedIncompatible,
      inconclusive: entry.inconclusive,
      other: entry.other,
      uncertaintyRatio:
        entry.findingIds.length > 0
          ? Number((entry.uncertainCount / entry.findingIds.length).toFixed(2))
          : 0,
      affectedRepositories: uniqueSorted(entry.affectedRepositories),
      findingIds: uniqueSorted(entry.findingIds),
      evidenceIds: uniqueSorted(entry.evidenceIds),
    }))
    .sort(
      (a, b) =>
        b.affectedRepositories.length - a.affectedRepositories.length ||
        b.totalFindings - a.totalFindings ||
        a.release.localeCompare(b.release),
    );

  const hasVerifiedExperiments =
    verifiedCompatibleCount > 0 || verifiedIncompatibleCount > 0;
  const limitations: string[] = [
    'Declared compatibility reflects semver range satisfaction only and does not prove runtime compatibility.',
  ];
  if (!hasVerifiedExperiments) {
    limitations.push(
      'No verified isolated runtime experiment findings are recorded in this artifact.',
    );
  }
  if (inconclusiveCount > 0 || environmentUnavailableCount > 0) {
    limitations.push(
      `${inconclusiveCount + environmentUnavailableCount} finding(s) are inconclusive or unavailable and cannot be treated as compatibility proof.`,
    );
  }
  if (evidenceGapCount > 0) {
    limitations.push(
      `${evidenceGapCount} snapshot(s) have no recorded declaration for ${data.package.name} (evidence gap).`,
    );
  }
  if (findings.length === 0) {
    limitations.push('No findings are recorded in this investigation artifact.');
  }

  return {
    repositoriesCount: repositories.length,
    snapshotsCount: snapshots.length,
    releasesCount: releases.length,
    findingsCount: findings.length,
    experimentsCount: experiments.length,
    evidenceCount: data.evidence.length,
    declaredCompatibleCount,
    declaredIncompatibleCount,
    verifiedCompatibleCount,
    verifiedIncompatibleCount,
    inconclusiveCount,
    environmentUnavailableCount,
    otherFindingsCount,
    evidenceGapCount,
    findingsWithLimitationsCount,
    hasVerifiedExperiments,
    statusBuckets,
    migrations,
    releaseImpacts,
    limitations,
  };
}

export type GraphNodeKind =
  | 'package'
  | 'repository'
  | 'release'
  | 'snapshot'
  | 'finding'
  | 'experiment';

export interface GraphNode {
  id: string;
  kind: GraphNodeKind;
  label: string;
  sublabel?: string;
  status?: string;
  evidenceIds: string[];
  x: number;
  y: number;
}

export interface GraphEdge {
  id: string;
  from: string;
  to: string;
  relation:
    | 'has_release'
    | 'has_snapshot'
    | 'evaluates'
    | 'tested_by'
    | 'concerns_release';
  label: string;
}

export interface RelationshipGraphData {
  nodes: GraphNode[];
  edges: GraphEdge[];
  truncated: boolean;
  totalNodes: number;
  totalEdges: number;
  omittedNodes: number;
  omittedEdges: number;
  width: number;
  height: number;
}

const COLUMN_X: Record<GraphNodeKind, number> = {
  package: 90,
  repository: 290,
  release: 500,
  snapshot: 500,
  finding: 740,
  experiment: 950,
};

export function buildRelationshipGraph(
  data: Investigation,
  options?: { maxNodes?: number; maxEdges?: number },
): RelationshipGraphData {
  const maxNodes = Math.max(1, options?.maxNodes ?? MAX_GRAPH_NODES);
  const maxEdges = Math.max(1, options?.maxEdges ?? MAX_GRAPH_EDGES);

  const rawNodes: Omit<GraphNode, 'x' | 'y'>[] = [];
  const rawEdges: GraphEdge[] = [];
  const nodeIds = new Set<string>();

  const addNode = (node: Omit<GraphNode, 'x' | 'y'>) => {
    if (nodeIds.has(node.id)) return;
    nodeIds.add(node.id);
    rawNodes.push(node);
  };

  const packageNodeId = `package:${data.package.name}`;
  addNode({
    id: packageNodeId,
    kind: 'package',
    label: data.package.name,
    sublabel: data.package.ecosystem,
    evidenceIds: [],
  });

  const sortedRepos = [...(data.repositories ?? [])].sort((a, b) =>
    a.id.localeCompare(b.id),
  );
  for (const repo of sortedRepos) {
    addNode({
      id: `repository:${repo.id}`,
      kind: 'repository',
      label: repo.id,
      sublabel: `${repo.owner}/${repo.name}`,
      evidenceIds: [],
    });
  }

  const sortedReleases = [...(data.releases ?? [])].sort((a, b) =>
    a.version.localeCompare(b.version),
  );
  for (const release of sortedReleases) {
    const id = `release:${release.version}`;
    addNode({
      id,
      kind: 'release',
      label: release.version,
      sublabel: release.publishedAt.slice(0, 10),
      evidenceIds: [release.evidenceId],
    });
    rawEdges.push({
      id: `edge:${packageNodeId}->${id}`,
      from: packageNodeId,
      to: id,
      relation: 'has_release',
      label: 'release',
    });
  }

  const sortedSnapshots = [...(data.snapshots ?? [])].sort((a, b) =>
    a.id.localeCompare(b.id),
  );
  for (const snapshot of sortedSnapshots) {
    const id = `snapshot:${snapshot.id}`;
    addNode({
      id,
      kind: 'snapshot',
      label: snapshot.commitSha.slice(0, 8),
      sublabel: snapshot.manifestPath,
      evidenceIds: [snapshot.evidenceId],
    });
    const repoNodeId = `repository:${snapshot.repositoryId}`;
    if (nodeIds.has(repoNodeId)) {
      rawEdges.push({
        id: `edge:${repoNodeId}->${id}`,
        from: repoNodeId,
        to: id,
        relation: 'has_snapshot',
        label: 'snapshot',
      });
    }
  }

  const sortedExperiments = [...(data.experiments ?? [])].sort((a, b) =>
    a.id.localeCompare(b.id),
  );
  for (const experiment of sortedExperiments) {
    const id = `experiment:${experiment.id}`;
    addNode({
      id,
      kind: 'experiment',
      label: experiment.id.replace(/^experiment:/, '').slice(0, 12),
      sublabel: `${experiment.baseline.outcome} → ${experiment.modified.outcome}`,
      status: experiment.modified.status ?? experiment.modified.outcome,
      evidenceIds: uniqueSorted([
        experiment.baseline.evidenceId,
        experiment.modified.evidenceId,
      ]),
    });
    const snapNodeId = `snapshot:${experiment.snapshotId}`;
    if (nodeIds.has(snapNodeId)) {
      rawEdges.push({
        id: `edge:${snapNodeId}->${id}`,
        from: snapNodeId,
        to: id,
        relation: 'tested_by',
        label: 'tested by',
      });
    }
  }

  const sortedFindings = [...(data.findings ?? [])].sort((a, b) =>
    a.id.localeCompare(b.id),
  );
  for (const finding of sortedFindings) {
    const id = `finding:${finding.id}`;
    addNode({
      id,
      kind: 'finding',
      label: finding.status.replaceAll('_', ' '),
      sublabel: `${finding.repository} @ ${finding.release}`,
      status: finding.status,
      evidenceIds: uniqueSorted(finding.evidenceIds),
    });
    if (finding.snapshotId) {
      const snapNodeId = `snapshot:${finding.snapshotId}`;
      if (nodeIds.has(snapNodeId)) {
        rawEdges.push({
          id: `edge:${snapNodeId}->${id}`,
          from: snapNodeId,
          to: id,
          relation: 'evaluates',
          label: 'evaluates',
        });
      }
    }
    const relNodeId = `release:${finding.release}`;
    if (nodeIds.has(relNodeId)) {
      rawEdges.push({
        id: `edge:${id}->${relNodeId}`,
        from: id,
        to: relNodeId,
        relation: 'concerns_release',
        label: 'release',
      });
    }
    if (finding.experimentId) {
      const expNodeId = `experiment:${finding.experimentId}`;
      if (nodeIds.has(expNodeId)) {
        rawEdges.push({
          id: `edge:${id}->${expNodeId}`,
          from: id,
          to: expNodeId,
          relation: 'tested_by',
          label: 'evidence',
        });
      }
    }
  }

  const totalNodes = rawNodes.length;
  const keptRawNodes = rawNodes.slice(0, maxNodes);
  const keptIds = new Set(keptRawNodes.map((node) => node.id));
  const candidateEdges = rawEdges.filter(
    (edge) => keptIds.has(edge.from) && keptIds.has(edge.to),
  );
  const totalEdges = rawEdges.length;
  const keptEdges = candidateEdges.slice(0, maxEdges);

  // Deterministic layered positions.
  const columnBuckets = new Map<string, Omit<GraphNode, 'x' | 'y'>[]>();
  for (const node of keptRawNodes) {
    const bucketKey = String(COLUMN_X[node.kind]);
    const list = columnBuckets.get(bucketKey) ?? [];
    list.push(node);
    columnBuckets.set(bucketKey, list);
  }

  let maxRows = 1;
  const positioned: GraphNode[] = [];
  for (const [xKey, list] of columnBuckets.entries()) {
    const x = Number(xKey);
    maxRows = Math.max(maxRows, list.length);
    list.forEach((node, index) => {
      positioned.push({
        ...node,
        x,
        y: 64 + index * 78,
      });
    });
  }

  const width = 1040;
  const height = Math.max(220, 96 + maxRows * 78);

  return {
    nodes: positioned,
    edges: keptEdges,
    truncated: totalNodes > maxNodes || totalEdges > maxEdges,
    totalNodes,
    totalEdges,
    omittedNodes: Math.max(0, totalNodes - keptRawNodes.length),
    omittedEdges: Math.max(0, totalEdges - keptEdges.length),
    width,
    height,
  };
}
