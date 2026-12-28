import { useMemo, useRef, useState } from 'react';
import type { PackageMetadata, Release } from './registry';
import { categories } from './github';
import { buildInvestigation } from './investigations';
import { saveInvestigation } from './investigationStore';
import {
  buildCompatibilityCsv,
  evaluateDeclaration,
  parseRelease,
  statusLabels,
  type DeclarationRow,
  type MatrixEvidence,
  type MatrixStatus,
} from './compatibility';

const releaseLimit = 20;
const pageSize = 20;

interface Finding {
  declaration: DeclarationRow;
  release: Release;
  status: MatrixStatus;
}

export function CompatibilityMatrix({
  metadata,
  evidence,
}: {
  metadata: PackageMetadata;
  evidence: MatrixEvidence[];
}) {
  const [versionQuery, setVersionQuery] = useState('');
  const [repository, setRepository] = useState('');
  const [status, setStatus] = useState('');
  const [page, setPage] = useState(0);
  const [saveStatus, setSaveStatus] = useState('');
  const [saveError, setSaveError] = useState('');
  const [saving, setSaving] = useState(false);
  const [selected, setSelected] = useState<Finding | null>(null);
  const evidencePanel = useRef<HTMLElement>(null);
  const selectedCell = useRef<HTMLButtonElement>(null);
  const repositories = [...new Set(evidence.map((entry) => entry.repository))];
  const activeRepository = repositories.includes(repository) ? repository : '';
  const matches = metadata.releases.filter((release) =>
    release.version.includes(versionQuery.trim()),
  );
  const releases = useMemo(
    () =>
      metadata.releases
        .filter((release) => release.version.includes(versionQuery.trim()))
        .slice(0, releaseLimit),
    [metadata.releases, versionQuery],
  );
  const findings = useMemo(() => {
    const versions = releases.map((release) => parseRelease(release.version));
    return evidence.flatMap((entry) => {
      if (activeRepository && entry.repository !== activeRepository) return [];
      const declarations = categories.flatMap((category) => {
        const range =
          entry.snapshot?.declarations[category + ':' + metadata.name];
        return range === undefined ? [] : [{ category, range }];
      });
      const rows: DeclarationRow[] = (
        declarations.length > 0 ? declarations : [{ category: '' }]
      ).map((declaration) => ({
        ...entry,
        ...declaration,
        id: [
          entry.repository,
          entry.path,
          entry.sha,
          declaration.category,
        ].join(':'),
      }));
      return rows.flatMap((declaration) => {
        const statuses = evaluateDeclaration(declaration, versions);
        if (status && !statuses.some((value) => value === status)) return [];
        return [{ declaration, statuses }];
      });
    });
  }, [activeRepository, evidence, metadata.name, releases, status]);

  const pages = Math.max(1, Math.ceil(findings.length / pageSize));
  const current = Math.min(page, pages - 1);
  const visible = findings.slice(current * pageSize, (current + 1) * pageSize);
  const currentSelection =
    selected &&
    visible.some((item) => item.declaration.id === selected.declaration.id) &&
    releases.includes(selected.release)
      ? selected
      : null;

  function resetView() {
    setPage(0);
    setSelected(null);
  }

  function filteredCells() {
    return findings.flatMap(({ declaration, statuses }) =>
      releases.flatMap((release, index) => {
        const cell = statuses[index]!;
        return status && cell !== status
          ? []
          : [{ declaration, release, status: cell }];
      }),
    );
  }

  async function save() {
    setSaving(true);
    setSaveStatus('');
    setSaveError('');
    try {
      const cells = filteredCells();
      const keys = new Set(
        cells.map(
          ({ declaration }) =>
            declaration.repository +
            ':' +
            declaration.path +
            ':' +
            declaration.sha,
        ),
      );
      const sources = evidence.filter((entry) =>
        keys.has(entry.repository + ':' + entry.path + ':' + entry.sha),
      );
      await saveInvestigation(buildInvestigation(metadata, cells, sources));
      setSaveStatus('Investigation saved.');
    } catch (failure) {
      setSaveError(
        failure instanceof Error
          ? failure.message
          : 'Saving the investigation failed.',
      );
    } finally {
      setSaving(false);
    }
  }

  function exportCsv() {
    const cells = filteredCells();
    const url = URL.createObjectURL(
      new Blob([buildCompatibilityCsv(metadata, cells)], {
        type: 'text/csv;charset=utf-8',
      }),
    );
    const link = document.createElement('a');
    link.href = url;
    link.download =
      metadata.name.replaceAll(/[@/]/g, '-') + '-declared-compatibility.csv';
    link.click();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  return (
    <section className="matrix" aria-label="Declared compatibility">
      <h2>Declared compatibility</h2>
      <p>
        Each cell compares an npm release with the range declared at a specific
        commit. Releases can postdate the commit. Runtime compatibility requires
        testing.
      </p>
      <div className="matrix-filters">
        <label>
          Repository
          <select
            value={activeRepository}
            onChange={(event) => {
              setRepository(event.target.value);
              resetView();
            }}
          >
            <option value="">All repositories</option>
            {repositories.map((name) => (
              <option key={name}>{name}</option>
            ))}
          </select>
        </label>
        <label>
          Release version
          <input
            value={versionQuery}
            maxLength={128}
            onChange={(event) => {
              setVersionQuery(event.target.value);
              resetView();
            }}
            placeholder="e.g. 4.18"
          />
        </label>
        <label>
          Finding
          <select
            value={status}
            onChange={(event) => {
              setStatus(event.target.value);
              resetView();
            }}
          >
            <option value="">All findings</option>
            {Object.entries(statusLabels).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </label>
        <button
          type="button"
          disabled={!findings.length || !releases.length}
          onClick={exportCsv}
        >
          Export filtered CSV
        </button>
        <button
          type="button"
          disabled={saving || !findings.length || !releases.length}
          onClick={() => void save()}
        >
          {saving ? 'Saving…' : 'Save filtered investigation'}
        </button>
      </div>
      <p role="status">
        {saveStatus && (
          <>
            {saveStatus} <a href="#/investigations">Open investigations</a>
          </>
        )}
      </p>
      {saveError && <p role="alert">{saveError}</p>}
      <p role="status">
        {findings.length} declaration rows · {releases.length} of{' '}
        {matches.length} matching releases
        {matches.length > releaseLimit &&
          ' · Latest 20 shown. Filter by version to find older releases.'}
      </p>
      {!releases.length || !findings.length ? (
        <p>No cells match the filters.</p>
      ) : (
        <>
          <div
            className="table matrix-scroll"
            role="region"
            tabIndex={0}
            aria-label="Release compatibility matrix"
          >
            <table>
              <thead>
                <tr>
                  <th scope="col">Repository and declaration</th>
                  {releases.map((release) => (
                    <th key={release.version} scope="col">
                      {release.version}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {visible.map(({ declaration, statuses }) => (
                  <tr key={declaration.id}>
                    <th scope="row">
                      <span>{declaration.repository}</span>
                      <small>
                        <code>{declaration.sha.slice(0, 8)}</code> ·{' '}
                        {declaration.committedAt.slice(0, 10)}
                      </small>
                      {declaration.category && (
                        <small>
                          {declaration.category}{' '}
                          <code>
                            {declaration.range || '(any stable version)'}
                          </code>
                        </small>
                      )}
                    </th>
                    {releases.map((release, index) => {
                      const findingStatus = statuses[index]!;
                      const active =
                        currentSelection?.declaration.id === declaration.id &&
                        currentSelection.release === release;
                      return (
                        <td key={release.version}>
                          {!status || status === findingStatus ? (
                            <button
                              type="button"
                              ref={active ? selectedCell : undefined}
                              className={'matrix-cell ' + findingStatus}
                              aria-pressed={active}
                              aria-label={
                                statusLabels[findingStatus] +
                                ' for ' +
                                release.version +
                                ' at ' +
                                declaration.repository +
                                ' ' +
                                declaration.sha.slice(0, 8) +
                                ' ' +
                                declaration.category
                              }
                              onClick={(event) => {
                                selectedCell.current = event.currentTarget;
                                setSelected({
                                  declaration,
                                  release,
                                  status: findingStatus,
                                });
                                requestAnimationFrame(() =>
                                  evidencePanel.current?.focus(),
                                );
                              }}
                            >
                              {statusLabels[findingStatus]}
                            </button>
                          ) : (
                            <>
                              <span aria-hidden="true">—</span>
                              <span className="sr-only">Filtered out</span>
                            </>
                          )}
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {pages > 1 && (
            <nav className="pagination" aria-label="Compatibility matrix pages">
              <button
                type="button"
                disabled={current === 0}
                onClick={() => {
                  setPage(current - 1);
                  setSelected(null);
                }}
              >
                Previous
              </button>
              <span>
                Page {current + 1} of {pages}
              </span>
              <button
                type="button"
                disabled={current + 1 >= pages}
                onClick={() => {
                  setPage(current + 1);
                  setSelected(null);
                }}
              >
                Next
              </button>
            </nav>
          )}
        </>
      )}
      {currentSelection && (
        <section
          className="matrix-evidence"
          tabIndex={-1}
          ref={evidencePanel}
          aria-label="Finding evidence"
        >
          <h3>Finding evidence</h3>
          <p>
            <strong>{statusLabels[currentSelection.status]}</strong> ·{' '}
            {metadata.name}@{currentSelection.release.version}
          </p>
          <dl>
            <dt>Release published (UTC)</dt>
            <dd>{currentSelection.release.publishedAt ?? 'Unavailable'}</dd>
            <dt>Registry source</dt>
            <dd>
              <a href={metadata.sourceUrl}>npm package metadata</a> · Retrieved{' '}
              {metadata.retrievedAt}
            </dd>
            <dt>Repository and manifest path</dt>
            <dd>
              {currentSelection.declaration.repository} ·{' '}
              <code>{currentSelection.declaration.path}</code>
            </dd>
            <dt>Commit and timestamp (UTC)</dt>
            <dd>
              <a
                href={
                  'https://github.com/' +
                  currentSelection.declaration.repository +
                  '/commit/' +
                  currentSelection.declaration.sha
                }
              >
                {currentSelection.declaration.sha}
              </a>{' '}
              · {currentSelection.declaration.committedAt}
            </dd>
            {currentSelection.declaration.category && (
              <>
                <dt>Declaration</dt>
                <dd>
                  {currentSelection.declaration.category} ·{' '}
                  <code>
                    {currentSelection.declaration.range || '(empty range)'}
                  </code>
                </dd>
              </>
            )}
            {currentSelection.declaration.snapshot ? (
              <>
                <dt>Manifest source</dt>
                <dd>
                  <a href={currentSelection.declaration.snapshot.sourceUrl}>
                    Manifest at commit
                  </a>{' '}
                  · Retrieved{' '}
                  {currentSelection.declaration.snapshot.retrievedAt}
                </dd>
                <dt>Manifest SHA-256</dt>
                <dd>
                  <code>
                    {currentSelection.declaration.snapshot.contentHash}
                  </code>
                </dd>
              </>
            ) : (
              <>
                <dt>Evidence gap</dt>
                <dd>
                  {currentSelection.declaration.issue ?? 'Manifest unavailable'}
                </dd>
              </>
            )}
          </dl>
          <button
            type="button"
            onClick={() => {
              selectedCell.current?.focus();
              setSelected(null);
            }}
          >
            Back to selected cell
          </button>
        </section>
      )}
    </section>
  );
}
