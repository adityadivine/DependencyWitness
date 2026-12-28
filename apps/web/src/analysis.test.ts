import { expect, test } from 'vitest';
import {
  buildRelationshipGraph,
  computeInvestigationMetrics,
  MAX_GRAPH_EDGES,
  MAX_GRAPH_NODES,
} from './analysis';
import type { Investigation } from './investigations';
import validExperiment from '../../../packages/contracts/fixtures/valid-experiment.json';

function baseInvestigation(): Investigation {
  return {
    schemaVersion: '1.0.0',
    id: 'inv-m08',
    createdAt: '2026-01-10T00:00:00Z',
    package: { ecosystem: 'npm', name: 'demo-pkg' },
    evidence: [
      {
        id: 'ev-reg-1',
        sourceUrl: 'https://example.invalid/reg/1',
        retrievedAt: '2026-01-10T00:00:00Z',
      },
      {
        id: 'ev-snap-1',
        sourceUrl: 'https://example.invalid/snap/1',
        retrievedAt: '2026-01-10T00:00:00Z',
        commitSha: '1'.repeat(40),
        path: 'package.json',
      },
      {
        id: 'ev-snap-2',
        sourceUrl: 'https://example.invalid/snap/2',
        retrievedAt: '2026-01-10T00:00:00Z',
        commitSha: '2'.repeat(40),
        path: 'package.json',
      },
      {
        id: 'ev-snap-3',
        sourceUrl: 'https://example.invalid/snap/3',
        retrievedAt: '2026-01-10T00:00:00Z',
        commitSha: '3'.repeat(40),
        path: 'package.json',
      },
    ],
    repositories: [
      {
        id: 'org/app',
        owner: 'org',
        name: 'app',
        url: 'https://example.invalid/org/app',
      },
    ],
    releases: [
      {
        version: '2.0.0',
        publishedAt: '2026-01-01T00:00:00Z',
        evidenceId: 'ev-reg-1',
      },
      {
        version: '1.5.0',
        publishedAt: '2025-12-01T00:00:00Z',
        evidenceId: 'ev-reg-1',
      },
    ],
    snapshots: [
      {
        id: 's1',
        repositoryId: 'org/app',
        commitSha: '1'.repeat(40),
        committedAt: '2025-11-01T00:00:00Z',
        manifestPath: 'package.json',
        evidenceId: 'ev-snap-1',
        declarations: [
          { name: 'demo-pkg', range: '^1.0.0', category: 'dependencies' },
        ],
      },
      {
        id: 's2',
        repositoryId: 'org/app',
        commitSha: '2'.repeat(40),
        committedAt: '2025-12-15T00:00:00Z',
        manifestPath: 'package.json',
        evidenceId: 'ev-snap-2',
        declarations: [
          { name: 'demo-pkg', range: '^2.0.0', category: 'dependencies' },
        ],
      },
      {
        id: 's3',
        repositoryId: 'org/app',
        commitSha: '3'.repeat(40),
        committedAt: '2026-01-05T00:00:00Z',
        manifestPath: 'package.json',
        evidenceId: 'ev-snap-3',
        declarations: [],
      },
    ],
    findings: [
      {
        id: 'f1',
        repository: 'org/app',
        release: '2.0.0',
        status: 'declared_incompatible',
        method: 'manifest_range',
        snapshotId: 's1',
        evidenceIds: ['ev-reg-1', 'ev-snap-1'],
        limitations: ['Declared range only.'],
      },
      {
        id: 'f2',
        repository: 'org/app',
        release: '2.0.0',
        status: 'inconclusive',
        method: 'manifest_range',
        snapshotId: 's3',
        evidenceIds: ['ev-reg-1', 'ev-snap-3'],
        limitations: ['Missing declaration.'],
      },
      {
        id: 'f3',
        repository: 'org/app',
        release: '1.5.0',
        status: 'declared_compatible',
        method: 'manifest_range',
        snapshotId: 's1',
        evidenceIds: ['ev-reg-1', 'ev-snap-1'],
        limitations: ['Declared range only.'],
      },
    ],
  };
}

test('separates declared, verified and inconclusive metrics with explicit uncertainty', () => {
  const metrics = computeInvestigationMetrics(baseInvestigation());
  expect(metrics.repositoriesCount).toBe(1);
  expect(metrics.snapshotsCount).toBe(3);
  expect(metrics.releasesCount).toBe(2);
  expect(metrics.declaredCompatibleCount).toBe(1);
  expect(metrics.declaredIncompatibleCount).toBe(1);
  expect(metrics.verifiedCompatibleCount).toBe(0);
  expect(metrics.verifiedIncompatibleCount).toBe(0);
  expect(metrics.inconclusiveCount).toBe(1);
  expect(metrics.evidenceGapCount).toBe(1);
  expect(metrics.hasVerifiedExperiments).toBe(false);
  expect(
    metrics.limitations.some((item) => item.includes('No verified isolated')),
  ).toBe(true);
  expect(
    metrics.limitations.some((item) => item.includes('evidence gap')),
  ).toBe(true);
});

test('computes chronological migration transitions with evidence links', () => {
  const metrics = computeInvestigationMetrics(baseInvestigation());
  expect(metrics.migrations).toHaveLength(2);
  expect(metrics.migrations[0]).toMatchObject({
    changeType: 'range_changed',
    fromRange: '^1.0.0',
    toRange: '^2.0.0',
    evidenceIds: ['ev-snap-1', 'ev-snap-2'],
  });
  expect(metrics.migrations[1]).toMatchObject({
    changeType: 'removed',
    fromRange: '^2.0.0',
    toRange: null,
    evidenceIds: ['ev-snap-2', 'ev-snap-3'],
  });
});

test('ranks release impacts with uncertainty ratios and evidence links', () => {
  const metrics = computeInvestigationMetrics(baseInvestigation());
  expect(metrics.releaseImpacts[0]).toMatchObject({
    release: '2.0.0',
    totalFindings: 2,
    declaredIncompatible: 1,
    inconclusive: 1,
    uncertaintyRatio: 0.5,
    affectedRepositories: ['org/app'],
    evidenceIds: ['ev-reg-1', 'ev-snap-1', 'ev-snap-3'],
  });
  expect(metrics.releaseImpacts[1]).toMatchObject({
    release: '1.5.0',
    totalFindings: 1,
    declaredCompatible: 1,
    uncertaintyRatio: 0,
    affectedRepositories: [],
  });
});

test('recognizes verified runtime experiment fixtures without conflating declared counts', () => {
  const metrics = computeInvestigationMetrics(
    validExperiment as unknown as Investigation,
  );
  expect(metrics.verifiedCompatibleCount).toBe(1);
  expect(metrics.declaredCompatibleCount).toBe(0);
  expect(metrics.hasVerifiedExperiments).toBe(true);
  const graph = buildRelationshipGraph(
    validExperiment as unknown as Investigation,
  );
  expect(graph.nodes.some((node) => node.kind === 'experiment')).toBe(true);
  expect(graph.edges.some((edge) => edge.relation === 'tested_by')).toBe(true);
  expect(graph.truncated).toBe(false);
});

test('builds a bounded relationship graph and flags truncation explicitly', () => {
  const data = baseInvestigation();
  for (let index = 0; index < MAX_GRAPH_NODES + 20; index += 1) {
    data.releases!.push({
      version: `3.0.${index}`,
      publishedAt: '2026-01-02T00:00:00Z',
      evidenceId: 'ev-reg-1',
    });
  }
  const graph = buildRelationshipGraph(data);
  expect(graph.nodes.length).toBeLessThanOrEqual(MAX_GRAPH_NODES);
  expect(graph.edges.length).toBeLessThanOrEqual(MAX_GRAPH_EDGES);
  expect(graph.truncated).toBe(true);
  expect(graph.omittedNodes).toBeGreaterThan(0);
  expect(graph.totalNodes).toBeGreaterThan(MAX_GRAPH_NODES);
});
