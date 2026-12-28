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

export interface ExperimentCommand {
  id: string;
  phase: string;
  argv: string[];
}

export interface ExperimentCommandResult {
  id: string;
  phase: string;
  argv: string[];
  status: string;
  exitCode: number | null;
  timedOut: boolean;
  cancelled: boolean;
  stdoutTruncated: boolean;
  stderrTruncated: boolean;
  containerCleanup: string;
}

export interface ExperimentCleanup {
  workspace: string;
  container: string;
  failures: string[];
}

export interface ExperimentRun {
  outcome: string;
  evidenceId: string;
  dependencyVersion?: string;
  status?: string;
  startedAt?: string;
  completedAt?: string;
  manifestSha256?: string;
  commandResults?: ExperimentCommandResult[];
  cleanup?: ExperimentCleanup;
}

export interface Experiment {
  id: string;
  snapshotId: string;
  targetVersion: string;
  baseline: ExperimentRun;
  modified: ExperimentRun;
  baselineVersion?: string;
  planDigest?: string;
  approvedAt?: string;
  commands?: ExperimentCommand[];
  limits?: unknown;
  isolation?: unknown;
}

const RUN_DETAIL_FIELDS = ['dependencyVersion', 'status', 'startedAt', 'completedAt', 'manifestSha256', 'commandResults', 'cleanup'] as const;
const EXPERIMENT_DETAIL_FIELDS = ['baselineVersion', 'approvedAt', 'commands', 'limits', 'isolation'] as const;

function cleanupFailed(run: ExperimentRun): boolean {
  return !!run.cleanup && (run.cleanup.workspace === 'cleanup_failed' || run.cleanup.container === 'cleanup_failed');
}

function exitedZero(result: ExperimentCommandResult): boolean {
  return result.status === 'exited' && result.exitCode === 0;
}

export function classifyExperiment(experiment: Experiment): string | null {
  if (!experiment || experiment.planDigest === undefined) return null;
  const baseline = experiment.baseline;
  const modified = experiment.modified;
  if (!baseline || !modified) return null;
  const statuses = [baseline.status, modified.status];
  if (statuses.includes('isolation_failed')) return 'environment_unavailable';
  if (![baseline, modified].every((run) => RUN_DETAIL_FIELDS.every((key) => run[key] !== undefined))) return null;
  if (cleanupFailed(baseline) || cleanupFailed(modified)) return 'inconclusive';
  if (baseline.status !== 'passed') return 'inconclusive';
  if (modified.status === 'passed') return 'verified_compatible';
  if (modified.status === 'failed') {
    const results = modified.commandResults ?? [];
    if (!results.length) return 'inconclusive';
    return ({ install: 'installation_failed', build: 'build_failed', test: 'tests_failed', compatibility: 'verified_incompatible' } as Record<string, string>)[results[results.length - 1]!.phase] ?? 'inconclusive';
  }
  return 'inconclusive';
}

function statusOutcomeValid(status: string | undefined, outcome: string): boolean {
  if (status === 'passed') return outcome === 'passed';
  if (status === 'failed') return outcome === 'failed';
  if (['timed_out', 'cancelled', 'isolation_failed', 'infrastructure_failed', 'not_run'].includes(status ?? '')) return outcome === 'unavailable';
  return false;
}

function resultsConsistent(experiment: Experiment, run: ExperimentRun, status: string | undefined): boolean {
  const commands = experiment.commands ?? [];
  const results = run.commandResults ?? [];
  if (results.length > commands.length) return false;
  for (let index = 0; index < results.length; index += 1) {
    const result = results[index]!;
    const command = commands[index]!;
    if (result.id !== command.id || result.phase !== command.phase || JSON.stringify(result.argv) !== JSON.stringify(command.argv)) return false;
  }
  const prior = results.slice(0, -1).every(exitedZero);
  const last = results[results.length - 1];
  if (status === 'passed') return results.length === commands.length && results.every(exitedZero);
  if (status === 'failed') return !!last && prior && last.status === 'exited' && typeof last.exitCode === 'number' && last.exitCode !== 0;
  if (status === 'timed_out' || status === 'cancelled') {
    if (!last) return status === 'cancelled';
    return prior && last.status === status;
  }
  if (status === 'infrastructure_failed') return !last || (prior && last.status === 'infrastructure_failed');
  if (status === 'isolation_failed' || status === 'not_run') return results.length === 0;
  return false;
}

export function checkHistoricalReferences(data: {
  evidence: { id: string }[];
  repositories?: { id: string }[];
  releases?: { version: string; evidenceId: string }[];
  snapshots?: { id: string; repositoryId: string; evidenceId: string }[];
  experiments?: Experiment[];
  findings: { id: string; evidenceIds: string[]; status: string; method?: string; release: string; snapshotId?: string; experimentId?: string }[];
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
    if (experiment.planDigest !== undefined) {
      const detailed = EXPERIMENT_DETAIL_FIELDS.every((key) => experiment[key] !== undefined) && [experiment.baseline, experiment.modified].every((run) => RUN_DETAIL_FIELDS.every((key) => run[key] !== undefined));
      if (!detailed) {
        errors.push('Incomplete experiment record: ' + experiment.id);
        continue;
      }
      if (experiment.baselineVersion === experiment.targetVersion) errors.push('Experiment versions must differ: ' + experiment.id);
      if (experiment.baseline.dependencyVersion !== experiment.baselineVersion) errors.push('Experiment baseline version mismatch: ' + experiment.id);
      if (experiment.modified.dependencyVersion !== experiment.targetVersion) errors.push('Experiment candidate version mismatch: ' + experiment.id);
      for (const [role, run] of [['baseline', experiment.baseline], ['modified', experiment.modified]] as const) {
        if (!statusOutcomeValid(run.status, run.outcome)) errors.push(`Invalid experiment run status: ${experiment.id}/${role}`);
        if (!resultsConsistent(experiment, run, run.status)) errors.push(`Invalid experiment command results: ${experiment.id}/${role}`);
      }
    }
  }
  for (const finding of data.findings) {
    if (finding.snapshotId) check(snapshots.has(finding.snapshotId), 'Unknown finding snapshot: ' + finding.snapshotId);
    const verified = finding.status === 'verified_compatible' || finding.status === 'verified_incompatible';
    if (!verified && finding.method !== 'local_experiment') continue;
    const experiment = experiments.get(finding.experimentId ?? '');
    if (!experiment) {
      errors.push((verified ? 'Invalid verified experiment: ' : 'Unknown experiment: ') + finding.id);
      continue;
    }
    if (experiment.planDigest === undefined) {
      errors.push((verified ? 'Invalid verified experiment: ' : 'Incomplete experiment record: ') + finding.id);
      continue;
    }
    const mismatch = experiment.snapshotId !== finding.snapshotId || experiment.targetVersion !== finding.release;
    if (mismatch) errors.push('Finding does not match its experiment: ' + finding.id);
    if (!finding.evidenceIds.includes(experiment.baseline.evidenceId) || !finding.evidenceIds.includes(experiment.modified.evidenceId)) errors.push('Finding omits experiment evidence: ' + finding.id);
    const expected = classifyExperiment(experiment);
    if (expected !== finding.status) {
      if (verified) errors.push('Invalid verified experiment: ' + finding.id);
      else if (expected !== null) errors.push('Finding status does not match experiment evidence: ' + finding.id);
    }
  }
  return errors;
}
