import { useMemo } from 'react';
import { computeInvestigationMetrics } from './analysis';
import { RelationshipGraph } from './RelationshipGraph';
import type { Investigation } from './investigations';

export function AnalysisPanel({ data }: { data: Investigation }) {
  const metrics = useMemo(() => computeInvestigationMetrics(data), [data]);
  const evidenceMap = useMemo(
    () => new Map(data.evidence.map((item) => [item.id, item])),
    [data.evidence],
  );

  return (
    <section className="analysis-panel" aria-label="Migration and impact analysis">
      <h3>Migration and impact metrics</h3>
      <dl className="metrics-grid">
        <div>
          <dt>Repositories</dt>
          <dd>{metrics.repositoriesCount}</dd>
        </div>
        <div>
          <dt>Snapshots</dt>
          <dd>{metrics.snapshotsCount}</dd>
        </div>
        <div>
          <dt>Releases</dt>
          <dd>{metrics.releasesCount}</dd>
        </div>
        <div>
          <dt>Declared compatible</dt>
          <dd>{metrics.declaredCompatibleCount}</dd>
        </div>
        <div>
          <dt>Verified compatible</dt>
          <dd>{metrics.verifiedCompatibleCount}</dd>
        </div>
        <div>
          <dt>Declared incompatible</dt>
          <dd>{metrics.declaredIncompatibleCount}</dd>
        </div>
        <div>
          <dt>Verified incompatible</dt>
          <dd>{metrics.verifiedIncompatibleCount}</dd>
        </div>
        <div>
          <dt>Inconclusive / unavailable</dt>
          <dd>
            {metrics.inconclusiveCount + metrics.environmentUnavailableCount}
          </dd>
        </div>
      </dl>

      <h4>Uncertainty and limitations</h4>
      <ul>
        {metrics.limitations.map((item, index) => (
          <li key={index}>{item}</li>
        ))}
      </ul>

      <h4>Release impact summary</h4>
      {metrics.releaseImpacts.length === 0 ? (
        <p>No release impact findings recorded.</p>
      ) : (
        <div
          className="table"
          role="region"
          tabIndex={0}
          aria-label="Release impact summary table"
        >
          <table>
            <thead>
              <tr>
                <th scope="col">Release</th>
                <th scope="col">Total</th>
                <th scope="col">Declared ok/no</th>
                <th scope="col">Verified ok/no</th>
                <th scope="col">Inconclusive</th>
                <th scope="col">Uncertainty</th>
                <th scope="col">Evidence</th>
              </tr>
            </thead>
            <tbody>
              {metrics.releaseImpacts.map((impact) => (
                <tr key={impact.release}>
                  <td>{impact.release}</td>
                  <td>{impact.totalFindings}</td>
                  <td>
                    {impact.declaredCompatible}/{impact.declaredIncompatible}
                  </td>
                  <td>
                    {impact.verifiedCompatible}/{impact.verifiedIncompatible}
                  </td>
                  <td>{impact.inconclusive}</td>
                  <td>{Math.round(impact.uncertaintyRatio * 100)}%</td>
                  <td>
                    {impact.evidenceIds.map((id) => {
                      const source = evidenceMap.get(id);
                      if (!source) return <span key={id}>{id} </span>;
                      return source.sourceUrl.startsWith('https://') ? (
                        <a
                          key={id}
                          href={source.sourceUrl}
                          className="evidence-link"
                          aria-label={`Evidence ${id} for release ${impact.release}`}
                        >
                          {id.slice(0, 16)}
                        </a>
                      ) : (
                        <code key={id} className="evidence-link">
                          {id.slice(0, 16)}
                        </code>
                      );
                    })}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <h4>Migration transitions</h4>
      {metrics.migrations.length === 0 ? (
        <p>
          No declaration range transitions observed across adjacent snapshots.
        </p>
      ) : (
        <div
          className="table"
          role="region"
          tabIndex={0}
          aria-label="Migration transitions table"
        >
          <table>
            <thead>
              <tr>
                <th scope="col">Repository</th>
                <th scope="col">Change</th>
                <th scope="col">From</th>
                <th scope="col">To</th>
                <th scope="col">Commits</th>
                <th scope="col">Evidence</th>
              </tr>
            </thead>
            <tbody>
              {metrics.migrations.map((transition) => (
                <tr key={transition.id}>
                  <td>{transition.repositoryId}</td>
                  <td>{transition.changeType.replaceAll('_', ' ')}</td>
                  <td>
                    {transition.fromRange ?? 'none'}
                    {transition.fromCategory
                      ? ` (${transition.fromCategory})`
                      : ''}
                  </td>
                  <td>
                    {transition.toRange ?? 'none'}
                    {transition.toCategory
                      ? ` (${transition.toCategory})`
                      : ''}
                  </td>
                  <td>
                    <code>{transition.fromCommitSha.slice(0, 8)}</code> →{' '}
                    <code>{transition.toCommitSha.slice(0, 8)}</code>
                  </td>
                  <td>{transition.evidenceIds.length} link(s)</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <RelationshipGraph data={data} />
    </section>
  );
}
