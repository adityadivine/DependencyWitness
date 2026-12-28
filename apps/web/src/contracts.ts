import Ajv2020 from 'ajv/dist/2020';
import addFormats from 'ajv-formats';
import schema from '../../../packages/contracts/schemas/investigation-v1.json';

const ajv = new Ajv2020({ allErrors: true, strict: true });
addFormats(ajv);
export const validateInvestigation = ajv.compile(schema);

export function checkEvidenceReferences(data: { evidence: { id: string }[]; findings: { id: string; evidenceIds: string[] }[] }): string[] {
  const errors: string[] = [];
  const ids = new Set<string>();
  for (const item of data.evidence) {
    if (ids.has(item.id)) errors.push('Duplicate evidence ID: ' + item.id);
    ids.add(item.id);
  }
  const findings = new Set<string>();
  for (const finding of data.findings) {
    if (findings.has(finding.id)) errors.push('Duplicate finding ID: ' + finding.id);
    findings.add(finding.id);
    for (const id of finding.evidenceIds) {
      if (!ids.has(id)) errors.push('Unknown evidence ID: ' + id);
    }
  }
  return errors;
}

export function checkHistoricalReferences(data: {
  evidence: { id: string }[];
  repositories?: { id: string }[];
  releases?: { version: string; evidenceId: string }[];
  snapshots?: { id: string; repositoryId: string; evidenceId: string }[];
  experiments?: { id: string; snapshotId: string; targetVersion: string; baseline: { outcome: string; evidenceId: string }; modified: { outcome: string; evidenceId: string } }[];
  findings: { id: string; evidenceIds: string[]; status: string; release: string; snapshotId?: string; experimentId?: string }[];
}): string[] {
  const errors = checkEvidenceReferences(data);
  const evidence = new Set(data.evidence.map(x => x.id));
  const index = <T extends { id: string }>(items: T[], label: string) => {
    const map = new Map<string, T>();
    for (const item of items) {
      if (map.has(item.id)) errors.push('Duplicate ' + label + ' ID: ' + item.id);
      map.set(item.id, item);
    }
    return map;
  };
  const repos = index(data.repositories ?? [], 'repository');
  const snapshots = index(data.snapshots ?? [], 'snapshot');
  const experiments = index(data.experiments ?? [], 'experiment');
  const check = (ok: boolean, message: string) => { if (!ok) errors.push(message); };
  for (const release of data.releases ?? []) check(evidence.has(release.evidenceId), 'Unknown release evidence: ' + release.evidenceId);
  for (const snapshot of snapshots.values()) {
    check(repos.has(snapshot.repositoryId), 'Unknown repository: ' + snapshot.repositoryId);
    check(evidence.has(snapshot.evidenceId), 'Unknown snapshot evidence: ' + snapshot.evidenceId);
  }
  for (const experiment of experiments.values()) {
    check(snapshots.has(experiment.snapshotId), 'Unknown experiment snapshot: ' + experiment.snapshotId);
    for (const run of [experiment.baseline, experiment.modified]) check(evidence.has(run.evidenceId), 'Unknown experiment evidence: ' + run.evidenceId);
  }
  for (const finding of data.findings) {
    if (finding.snapshotId) check(snapshots.has(finding.snapshotId), 'Unknown finding snapshot: ' + finding.snapshotId);
    if (finding.status === 'verified_compatible' || finding.status === 'verified_incompatible') {
      const experiment = experiments.get(finding.experimentId ?? '');
      check(!!experiment && experiment.snapshotId === finding.snapshotId && experiment.targetVersion === finding.release && experiment.baseline.outcome === 'passed' && experiment.modified.outcome === (finding.status === 'verified_compatible' ? 'passed' : 'failed') && finding.evidenceIds.includes(experiment.baseline.evidenceId) && finding.evidenceIds.includes(experiment.modified.evidenceId), 'Invalid verified experiment: ' + finding.id);
    }
  }
  return errors;
}
