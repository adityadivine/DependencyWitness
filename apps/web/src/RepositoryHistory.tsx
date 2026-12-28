import { useEffect, useMemo, useRef, useState } from 'react';
import {
  GitHubHistoryClient,
  GitHubRequestError,
  categories,
  historyPageLimit,
  historyPageSize,
  manifestPath,
  parseRepository,
  repositoryLimit,
  requestLimit,
  type ManifestCommit,
  type ManifestSnapshot,
  type Repository,
} from './github';
import { compareSnapshots } from './history';
import { CompatibilityMatrix } from './CompatibilityMatrix';
import type { PackageMetadata } from './registry';

interface HistoryRow extends ManifestCommit {
  snapshot?: ManifestSnapshot;
  issue?: string;
}
interface RepositoryResult {
  repository: Repository;
  path: string;
  rows: HistoryRow[];
  pending: ManifestCommit[];
  page: number;
  next: boolean;
  anchor?: string;
  issue?: string;
}

function parseTargets(input: string, path: string): RepositoryResult[] {
  manifestPath(path);
  const lines = input
    .split('\n')
    .map((line) => line.trim())
    .filter(Boolean);
  if (!lines.length || lines.length > repositoryLimit)
    throw new Error('Enter one to five public GitHub repositories.');
  const repositories = new Map<string, Repository>();
  for (const line of lines) {
    const repository = parseRepository(line);
    repositories.set(
      (repository.owner + '/' + repository.name).toLowerCase(),
      repository,
    );
  }
  return Array.from(repositories.values(), (repository) => ({
    repository,
    path,
    rows: [],
    pending: [],
    page: 1,
    next: true,
  }));
}

function hasMore(result: RepositoryResult) {
  return (
    result.pending.length > 0 ||
    (result.next && result.page <= historyPageLimit)
  );
}

function RepositoryEvidence({
  result,
  packageName,
}: {
  result: RepositoryResult;
  packageName: string;
}) {
  const { repository, path, rows } = result;
  return (
    <article>
      <h3>
        {repository.owner}/{repository.name}
      </h3>
      <p>
        <code>{path}</code> · {rows.length} commits inspected
      </p>
      {result.issue && <p role="alert">{result.issue}</p>}
      {result.next && result.page > historyPageLimit && (
        <p>
          More commits exist beyond the {historyPageLimit * historyPageSize}
          -commit limit.
        </p>
      )}
      {rows.length > 0 && (
        <div
          className="table"
          tabIndex={0}
          role="region"
          aria-label={
            repository.owner + '/' + repository.name + ' commit history'
          }
        >
          <table>
            <thead>
              <tr>
                <th scope="col">Commit evidence</th>
                <th scope="col">Committed (UTC)</th>
                <th scope="col">Declared ranges</th>
                <th scope="col">Changes from previous commit</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row, index) => {
                const snapshot = row.snapshot;
                const older = rows[index + 1]?.snapshot;
                const changes =
                  snapshot && older
                    ? compareSnapshots(older, snapshot, packageName)
                    : null;
                const declarations = snapshot
                  ? categories.flatMap((category) => {
                      const range =
                        snapshot.declarations[category + ':' + packageName];
                      return range === undefined
                        ? []
                        : [
                            <div key={category}>
                              {category}: {range}
                            </div>,
                          ];
                    })
                  : [];
                return (
                  <tr key={row.sha}>
                    <td>
                      <a
                        href={
                          'https://github.com/' +
                          repository.owner +
                          '/' +
                          repository.name +
                          '/commit/' +
                          row.sha
                        }
                        title={row.sha}
                      >
                        {row.sha.slice(0, 8)}
                      </a>
                      {snapshot && (
                        <details>
                          <summary>Provenance</summary>
                          <a href={snapshot.sourceUrl}>Manifest at commit</a>
                          <div>Retrieved {snapshot.retrievedAt}</div>
                          <div>
                            SHA-256{' '}
                            <code className="history-hash">
                              {snapshot.contentHash}
                            </code>
                          </div>
                        </details>
                      )}
                    </td>
                    <td>
                      <time dateTime={row.committedAt}>{row.committedAt}</time>
                    </td>
                    <td>
                      {row.issue ??
                        (declarations.length ? declarations : 'Not declared')}
                    </td>
                    <td>
                      {changes
                        ? changes.length
                          ? changes.map((change) => (
                              <div key={change.kind + change.category}>
                                {change.kind.replace('_', ' ')} ·{' '}
                                {change.category} · {change.before ?? 'absent'}{' '}
                                → {change.after ?? 'absent'}
                              </div>
                            ))
                          : 'No declaration change'
                        : 'Comparison unavailable'}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </article>
  );
}

export function RepositoryHistory({ metadata }: { metadata: PackageMetadata }) {
  const packageName = metadata.name;
  const [repos, setRepos] = useState('');
  const [path, setPath] = useState('package.json');
  const [results, setResults] = useState<RepositoryResult[]>([]);
  const matrixEvidence = useMemo(
    () =>
      results.flatMap((result) =>
        result.rows.map((row) => ({
          ...row,
          repository: result.repository.owner + '/' + result.repository.name,
          path: result.path,
        })),
      ),
    [results],
  );
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const active = useRef<AbortController | null>(null);
  const [client] = useState(() => new GitHubHistoryClient());
  useEffect(() => () => active.current?.abort(), []);

  async function investigate(targets: RepositoryResult[]) {
    const controller = new AbortController();
    active.current = controller;
    client.startBatch();
    setBusy(true);
    setError('');
    const working = targets.map((target) => ({
      ...target,
      rows: [...target.rows],
      pending: [...target.pending],
    }));
    const publish = () =>
      setResults(
        working.map((target) => ({
          ...target,
          rows: [...target.rows],
          pending: [...target.pending],
        })),
      );
    const timer = setTimeout(() => controller.abort(), 45_000);
    publish();
    try {
      for (const result of working) {
        if (!hasMore(result)) continue;
        if (!result.pending.length) {
          try {
            result.anchor ??= await client.resolveHead(
              result.repository,
              controller.signal,
            );
            const { commits, next } = await client.listManifestCommits(
              result.repository,
              result.path,
              controller.signal,
              result.page,
              result.anchor,
            );
            const seen = new Set(result.rows.map((row) => row.sha));
            result.pending = commits.filter((commit) => {
              if (seen.has(commit.sha)) return false;
              seen.add(commit.sha);
              return true;
            });
            result.next = next;
            result.page++;
            if (!commits.length && !result.rows.length)
              result.issue = 'No commits found for this manifest path.';
          } catch (failure) {
            if (
              !(failure instanceof GitHubRequestError) ||
              ![404, 409, 451].includes(failure.status ?? 0)
            )
              throw failure;
            result.issue = failure.message;
            result.next = false;
          }
        }
        for (const commit of [...result.pending]) {
          let row: HistoryRow;
          try {
            const snapshot = await client.fetchManifest(
              result.repository,
              result.path,
              commit,
              controller.signal,
            );
            row = { ...commit, snapshot };
          } catch (failure) {
            if (
              controller.signal.aborted ||
              (failure instanceof GitHubRequestError && failure.status !== 404)
            )
              throw failure;
            row = {
              ...commit,
              issue:
                failure instanceof GitHubRequestError
                  ? 'Manifest missing at this commit'
                  : failure instanceof Error
                    ? failure.message
                    : 'Manifest unavailable',
            };
          }
          result.rows.push(row);
          result.pending.shift();
          publish();
        }
        publish();
      }
    } catch (failure) {
      setError(
        controller.signal.aborted
          ? 'History retrieval stopped. Retrieved evidence is available below.'
          : failure instanceof Error
            ? failure.message
            : 'History retrieval failed.',
      );
    } finally {
      clearTimeout(timer);
      publish();
      setBusy(false);
    }
  }

  const snapshots = results.reduce(
    (total, result) => total + result.rows.filter((row) => row.snapshot).length,
    0,
  );
  return (
    <section className="history" aria-label="Repository history">
      <h2>Repository history</h2>
      <p>
        Inspect changes to <strong>{packageName}</strong> declarations across up
        to five repositories, with up to 30 commits per repository. Runtime
        compatibility requires separate testing.
      </p>
      <form
        onSubmit={(event) => {
          event.preventDefault();
          try {
            void investigate(parseTargets(repos, path.trim()));
          } catch (failure) {
            setError(
              failure instanceof Error
                ? failure.message
                : 'Invalid history inputs.',
            );
          }
        }}
      >
        <label>
          Public GitHub repositories, one per line
          <textarea
            required
            rows={3}
            maxLength={1024}
            value={repos}
            onChange={(event) => setRepos(event.target.value)}
            placeholder="owner/repository"
          />
        </label>
        <label>
          Manifest path in each repository
          <input
            required
            maxLength={512}
            value={path}
            onChange={(event) => setPath(event.target.value)}
          />
        </label>
        <button disabled={busy}>Investigate history</button>
        {results.some(hasMore) && (
          <button
            type="button"
            disabled={busy}
            onClick={() => void investigate(results)}
          >
            Continue history
          </button>
        )}
        {busy && (
          <button type="button" onClick={() => active.current?.abort()}>
            Cancel
          </button>
        )}
      </form>
      <p role="status">
        {busy && 'Retrieving history… '}
        {snapshots} snapshots retrieved · {client.used} of {requestLimit}{' '}
        requests this batch
        {client.remaining !== null &&
          ' · ' + client.remaining + ' requests remaining on GitHub'}
      </p>
      {error && <p role="alert">{error}</p>}
      {results.map((result) => (
        <RepositoryEvidence
          key={result.repository.owner + '/' + result.repository.name}
          result={result}
          packageName={packageName}
        />
      ))}
      {matrixEvidence.length > 0 && (
        <CompatibilityMatrix metadata={metadata} evidence={matrixEvidence} />
      )}
    </section>
  );
}
