import { useEffect, useState } from 'react';
import {
  deleteInvestigation,
  listInvestigations,
  renameInvestigation,
  saveInvestigation,
  type SavedInvestigation,
} from './investigationStore';
import { AnalysisPanel } from './AnalysisPanel';
import { SiteHeader } from './components/SiteHeader';
import {
  importInvestigation,
  serializeInvestigation,
  verifyInvestigation,
  type Investigation,
} from './investigations';

const exampleInvestigation = verifyInvestigation({
  schemaVersion: '1.0.0',
  id: 'synthetic-report',
  createdAt: '2025-02-01T00:00:00Z',
  package: { ecosystem: 'npm', name: 'example-package' },
  evidence: [
    {
      id: 'registry',
      sourceUrl: 'https://example.invalid/registry',
      retrievedAt: '2025-02-01T00:00:00Z',
    },
    {
      id: 'manifest',
      sourceUrl: 'https://example.invalid/manifest',
      retrievedAt: '2025-02-01T00:00:00Z',
      commitSha: 'a'.repeat(40),
      path: 'package.json',
      sha256: 'b'.repeat(64),
    },
  ],
  releases: [
    {
      version: '1.2.0',
      publishedAt: '2025-01-01T00:00:00Z',
      evidenceId: 'registry',
    },
  ],
  repositories: [
    {
      id: 'example/project',
      owner: 'example',
      name: 'project',
      url: 'https://example.invalid/project',
    },
  ],
  snapshots: [
    {
      id: 'snapshot',
      repositoryId: 'example/project',
      commitSha: 'a'.repeat(40),
      committedAt: '2025-01-10T00:00:00Z',
      manifestPath: 'package.json',
      evidenceId: 'manifest',
      declarations: [
        { name: 'example-package', range: '^1.0.0', category: 'dependencies' },
      ],
    },
  ],
  findings: [
    {
      id: 'finding',
      repository: 'example/project',
      release: '1.2.0',
      status: 'declared_compatible',
      method: 'manifest_range',
      evidenceIds: ['registry', 'manifest'],
      snapshotId: 'snapshot',
      limitations: ['Synthetic data for demonstration.'],
    },
  ],
});

export function InvestigationLibrary() {
  const [records, setRecords] = useState<SavedInvestigation[]>([]);
  const [selectedId, setSelectedId] = useState('');
  const [title, setTitle] = useState('');
  const [notice, setNotice] = useState('');
  const [error, setError] = useState('');
  const [pending, setPending] = useState(true);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const selected = records.find((record) => record.id === selectedId);
  const example = selectedId === 'synthetic-example' && !selected;

  useEffect(() => {
    let active = true;
    void listInvestigations()
      .then((data) => {
        if (active) setRecords(data);
      })
      .catch((failure) => {
        if (active) setError(String(failure));
      })
      .finally(() => {
        if (active) setPending(false);
      });
    return () => {
      active = false;
    };
  }, []);

  async function change(action: () => Promise<void>, message: string) {
    setPending(true);
    setNotice('');
    setError('');
    try {
      await action();
      setRecords(await listInvestigations());
      setNotice(message);
    } catch (failure) {
      setError(
        failure instanceof Error
          ? failure.message
          : 'Investigation operation failed.',
      );
    } finally {
      setPending(false);
    }
  }

  function download() {
    if (!selected) return;
    try {
      const data = serializeInvestigation(selected.data);
      const url = URL.createObjectURL(
        new Blob([data], { type: 'application/json' }),
      );
      const link = document.createElement('a');
      link.href = url;
      link.download = 'dependencywitness-investigation.json';
      link.click();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : 'Export failed.');
    }
  }

  return (
    <>
      <SiteHeader active="investigations" />
      <main className="shell">
        <div className="intro">
          <h1>Saved investigations</h1>
          <p>
            Investigations are stored in this browser. Export a JSON copy to
            move one between devices.
          </p>
        </div>
      <label>
        Import investigation JSON{' '}
        <input
          type="file"
          accept=".json,application/json"
          disabled={pending}
          onChange={(event) => {
            const file = event.currentTarget.files?.[0];
            event.currentTarget.value = '';
            if (!file) return;
            void change(async () => {
              const data = await importInvestigation(file);
              await saveInvestigation(data);
              setSelectedId(data.id);
              setTitle(data.package.name);
            }, 'Investigation imported.');
          }}
        />
      </label>
      {error && <p role="alert">{error}</p>}
      <p role="status">{pending ? 'Working…' : notice}</p>
      {records.length === 0 && !pending && (
        <p>
          No saved investigations. Save a filtered matrix from the explorer or
          import an investigation file.
        </p>
      )}
      {records.length > 0 && (
        <ul className="investigation-list">
          {records.map((record) => (
            <li key={record.id}>
              <button
                type="button"
                aria-pressed={record.id === selectedId}
                onClick={() => {
                  setSelectedId(record.id);
                  setTitle(record.title);
                  setConfirmDelete(false);
                }}
              >
                {record.title}
              </button>{' '}
              <small>
                {record.data.package.name} ·{' '}
                {record.data.createdAt.slice(0, 10)}
              </small>
            </li>
          ))}
        </ul>
      )}
        <button
          type="button"
          className="btn-secondary"
          onClick={() => {
            setSelectedId('synthetic-example');
            setConfirmDelete(false);
          }}
        >
          Show example report
        </button>
      {example && (
        <section aria-label="Example report">
          <h2>Example report</h2>
          <p>
            Synthetic example. This report contains no live package, repository,
            or compatibility results.
          </p>
          <p>
            A saved report shows publication dates, manifest commits,
            declarations, finding counts and source evidence when those records
            are present.
          </p>
          <InvestigationReport data={exampleInvestigation} />
        </section>
      )}
      {selected && (
        <section aria-label="Investigation report">
          <h2>{selected.title}</h2>
          <form
            className="search"
            onSubmit={(event) => {
              event.preventDefault();
              void change(
                () => renameInvestigation(selected.id, title),
                'Investigation renamed.',
              );
            }}
          >
            <label>
              Investigation name{' '}
              <input
                maxLength={100}
                required
                value={title}
                onChange={(event) => setTitle(event.target.value)}
              />
            </label>
            <button disabled={pending} type="submit">
              Rename
            </button>
          </form>
          <div className="search">
            <button type="button" onClick={download}>
              Export investigation JSON
            </button>
            <button
              type="button"
              disabled={pending}
              onClick={() => setConfirmDelete(true)}
            >
              Delete investigation
            </button>
          </div>
          {confirmDelete && (
            <div role="group" aria-label="Confirm deletion">
              <p>Delete this local copy of {selected.title}?</p>
              <button
                type="button"
                disabled={pending}
                onClick={() =>
                  void change(async () => {
                    await deleteInvestigation(selected.id);
                    setSelectedId('');
                    setConfirmDelete(false);
                  }, 'Investigation deleted.')
                }
              >
                Confirm delete
              </button>{' '}
              <button type="button" onClick={() => setConfirmDelete(false)}>
                Cancel
              </button>
            </div>
          )}
          <InvestigationReport key={selected.id} data={selected.data} />
        </section>
      )}
      <footer className="site-footer">
        <span>DependencyWitness · MIT License</span>
        <span>Declared compatibility does not prove runtime compatibility.</span>
      </footer>
    </main>
    </>
  );
}

function InvestigationReport({ data }: { data: Investigation }) {
  const [limit, setLimit] = useState(30);
  const evidence = new Map(data.evidence.map((item) => [item.id, item]));
  const repositories = new Map(
    data.repositories?.map((repository) => [repository.id, repository]),
  );
  const counts = new Map<string, number>();
  for (const finding of data.findings)
    counts.set(finding.status, (counts.get(finding.status) ?? 0) + 1);
  const timeline = [
    ...(data.releases ?? []).map((release) => ({
      key: 'release:' + release.version,
      at: release.publishedAt,
      name: 'Published ' + release.version,
      source: evidence.get(release.evidenceId),
      declarations: [],
    })),
    ...(data.snapshots ?? []).map((snapshot) => ({
      key: 'snapshot:' + snapshot.id,
      at: snapshot.committedAt,
      name:
        'Manifest at ' +
        snapshot.commitSha.slice(0, 8) +
        ' · ' +
        (repositories.get(snapshot.repositoryId)?.id ?? snapshot.repositoryId),
      source: evidence.get(snapshot.evidenceId),
      declarations: snapshot.declarations,
    })),
  ].sort((a, b) => Date.parse(b.at) - Date.parse(a.at));
  return (
    <>
      <p>
        {data.package.name} · Saved {data.createdAt}
      </p>
      <p>
        Figures summarize findings in the saved artifact. Imported claims are
        supplied by the file’s author.
      </p>
      <AnalysisPanel data={data} />
      <h3>Findings</h3>
      {counts.size ? (
        <ul>
          {[...counts].map(([status, count]) => (
            <li key={status}>
              {status.replaceAll('_', ' ')} · {count}
            </li>
          ))}
        </ul>
      ) : (
        <p>No findings recorded.</p>
      )}
      {data.findings.slice(0, limit).map((finding) => (
        <details key={finding.id}>
          <summary>
            {finding.repository} · {finding.release} ·{' '}
            {finding.status.replaceAll('_', ' ')}
          </summary>
          <p>Method {finding.method}</p>
          {finding.limitations.map((item, index) => (
            <p key={index}>{item}</p>
          ))}
          <ul>
            {finding.evidenceIds.map((id) => {
              const source = evidence.get(id);
              return (
                <li key={id}>
                  {source ? (
                    <>
                      {source.sourceUrl.startsWith('https://') ? (
                        <a href={source.sourceUrl}>Source</a>
                      ) : (
                        <code>{source.sourceUrl}</code>
                      )}{' '}
                      · Retrieved {source.retrievedAt}
                      {source.sha256 && (
                        <div>
                          SHA-256 <code>{source.sha256}</code>
                        </div>
                      )}
                    </>
                  ) : (
                    'Evidence unavailable'
                  )}
                </li>
              );
            })}
          </ul>
        </details>
      ))}
      {data.findings.length > limit && (
        <button type="button" onClick={() => setLimit(limit + 30)}>
          Show more findings
        </button>
      )}
      <h3>Timeline</h3>
      {timeline.length ? (
        <ol className="investigation-timeline">
          {timeline.slice(0, limit).map((event) => (
            <li key={event.key}>
              <time dateTime={event.at}>{event.at}</time> · {event.name}
              {event.source && (
                <details>
                  <summary>Evidence</summary>
                  <p>
                    {event.source.sourceUrl.startsWith('https://') ? (
                      <a href={event.source.sourceUrl}>Source</a>
                    ) : (
                      <code>{event.source.sourceUrl}</code>
                    )}{' '}
                    · Retrieved {event.source.retrievedAt}
                  </p>
                  {event.source.path && (
                    <p>
                      Path <code>{event.source.path}</code>
                    </p>
                  )}
                  {event.source.sha256 && (
                    <p>
                      SHA-256 <code>{event.source.sha256}</code>
                    </p>
                  )}
                  {event.declarations.length > 0 && (
                    <ul>
                      {event.declarations.map((declaration, index) => (
                        <li key={index}>
                          {declaration.category} · {declaration.name}{' '}
                          <code>{declaration.range}</code>
                        </li>
                      ))}
                    </ul>
                  )}
                </details>
              )}
            </li>
          ))}
        </ol>
      ) : (
        <p>No release or manifest timestamps recorded.</p>
      )}
      {timeline.length > limit && (
        <button type="button" onClick={() => setLimit(limit + 30)}>
          Show more timeline events
        </button>
      )}
    </>
  );
}
