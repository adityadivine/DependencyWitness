const QUICK_PACKAGES = ['express', 'react', 'vite', '@types/node', 'lodash'];

export function QuickPackages({
  onSelect,
}: {
  onSelect: (pkg: string) => void;
}) {
  return (
    <div className="quick-row" aria-label="Example npm packages">
      <span className="quick-label">Examples</span>
      {QUICK_PACKAGES.map((pkg) => (
        <button
          key={pkg}
          type="button"
          className="quick-link"
          onClick={() => onSelect(pkg)}
        >
          {pkg}
        </button>
      ))}
    </div>
  );
}

export function LandingShowcase() {
  return (
    <div className="ledger-landing">
      {/* Forensic ledger specimen (explicitly illustrative, no fabricated live claims) */}
      <figure
        className="ledger-specimen"
        aria-label="Illustrative investigation ledger layout"
      >
        <div className="ledger-head" aria-hidden="true">
          <span>SPECIMEN LEDGER</span>
          <span>ILLUSTRATIVE SCHEMA v1.0.0 — NOT LIVE DATA</span>
        </div>
        <div className="ledger-table-wrap" aria-hidden="true">
          <table className="ledger-table">
            <thead>
              <tr>
                <th>Commit</th>
                <th>Manifest</th>
                <th>Declared</th>
                <th>Candidate</th>
                <th>Range status</th>
                <th>Runtime</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <td>
                  <code>a1f9c2e4</code>
                </td>
                <td>package.json</td>
                <td>
                  <code>^4.18.0</code>
                </td>
                <td>
                  <code>4.18.2</code>
                </td>
                <td>
                  <span className="status-dot status-ok" /> Satisfies
                </td>
                <td className="ledger-muted">Not tested</td>
              </tr>
              <tr>
                <td>
                  <code>8d3b70f1</code>
                </td>
                <td>package.json</td>
                <td>
                  <code>^4.18.0</code>
                </td>
                <td>
                  <code>5.0.0</code>
                </td>
                <td>
                  <span className="status-dot status-err" /> Outside range
                </td>
                <td className="ledger-muted">Not tested</td>
              </tr>
              <tr>
                <td>
                  <code>4c02e9ab</code>
                </td>
                <td>package.json</td>
                <td>
                  <code>^4.18.0</code>
                </td>
                <td>
                  <code>5.0.0</code>
                </td>
                <td>
                  <span className="status-dot status-err" /> Outside range
                </td>
                <td>
                  <span className="status-dot status-warn" /> Inconclusive
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </figure>

      {/* Hairline specification index (replaces generic 3-card icon grid) */}
      <section className="spec-list" aria-label="Core capabilities">
        <div className="spec-row">
          <span className="spec-index">01</span>
          <h3 className="spec-title">Exact-commit provenance</h3>
          <p className="spec-desc">
            Path-specific manifests pinned to exact Git commit SHAs with UTC
            timestamps, source URLs, and SHA-256 content digests.
          </p>
        </div>
        <div className="spec-row">
          <span className="spec-index">02</span>
          <h3 className="spec-title">Declared vs. verified separation</h3>
          <p className="spec-desc">
            npm semver range satisfaction is tracked strictly apart from runtime
            test evidence. A range match is never reported as runtime proof.
          </p>
        </div>
        <div className="spec-row">
          <span className="spec-index">03</span>
          <h3 className="spec-title">Isolated local verification</h3>
          <p className="spec-desc">
            Optional Docker or Podman baseline/candidate experiments with
            explicit plan approval, resource limits, network isolation, and
            verified cleanup.
          </p>
        </div>
        <div className="spec-row">
          <span className="spec-index">04</span>
          <h3 className="spec-title">Portable artifacts & local AI</h3>
          <p className="spec-desc">
            Schema-validated JSON exports for browser storage or the independent
            Python CLI, with optional loopback-only RAG and citation validation.
          </p>
        </div>
      </section>
    </div>
  );
}
