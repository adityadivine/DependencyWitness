const QUICK_PACKAGES = ['express', 'react', 'vite', '@types/node', 'lodash'];

export function QuickPackages({
  onSelect,
}: {
  onSelect: (pkg: string) => void;
}) {
  return (
    <div className="quick-row" aria-label="Example npm packages">
      <span className="quick-label">Try:</span>
      {QUICK_PACKAGES.map((pkg) => (
        <button
          key={pkg}
          type="button"
          className="quick-chip"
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
    <div className="landing-sections">
      {/* Subtle architectural product preview (explicitly illustrative, no live claims) */}
      <figure
        className="preview-window"
        aria-label="Illustrative investigation workflow preview"
      >
        <div className="preview-chrome" aria-hidden="true">
          <span className="preview-dot" />
          <span className="preview-dot" />
          <span className="preview-dot" />
          <span className="preview-title">
            dependencywitness · illustrative workflow preview
          </span>
        </div>
        <div className="preview-grid" aria-hidden="true">
          <div className="preview-col">
            <div className="preview-col-head">Manifest snapshots</div>
            <div className="preview-item active">
              <code>a1f9c2e4</code>
              <span>package.json</span>
            </div>
            <div className="preview-item">
              <code>8d3b70f1</code>
              <span>package.json</span>
            </div>
            <div className="preview-item">
              <code>4c02e9ab</code>
              <span>package.json</span>
            </div>
          </div>
          <div className="preview-col preview-col-wide">
            <div className="preview-col-head">
              Declared range vs. runtime evidence
            </div>
            <div className="preview-matrix-row">
              <span className="preview-pkg">^4.18.0</span>
              <span className="pill pill-ok">Satisfies 4.18.2</span>
              <span className="pill pill-ok">Satisfies 4.21.0</span>
              <span className="pill pill-err">Outside 5.0.0</span>
            </div>
            <div className="preview-matrix-row">
              <span className="preview-pkg">Experiment</span>
              <span className="pill pill-neutral">Baseline pass</span>
              <span className="pill pill-warn">Inconclusive</span>
              <span className="pill pill-neutral">Isolated</span>
            </div>
            <div className="preview-note">
              Illustrative layout only — search a package above to inspect real
              npm and GitHub evidence.
            </div>
          </div>
          <div className="preview-col">
            <div className="preview-col-head">Provenance</div>
            <div className="preview-kv">
              <span>Commit</span>
              <code>exact SHA</code>
            </div>
            <div className="preview-kv">
              <span>Digest</span>
              <code>sha256:…</code>
            </div>
            <div className="preview-kv">
              <span>Sandbox</span>
              <code>network=none</code>
            </div>
          </div>
        </div>
      </figure>

      {/* 3-column engineering capability strip */}
      <section className="feature-grid" aria-label="Core capabilities">
        <article className="feature-card">
          <svg
            width="18"
            height="18"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.6"
            strokeLinecap="round"
            strokeLinejoin="round"
            aria-hidden="true"
            className="feature-icon"
          >
            <circle cx="12" cy="12" r="3" />
            <path d="M3 12h6M15 12h6" />
          </svg>
          <h3>Exact-commit history</h3>
          <p>
            Retrieve path-specific manifests pinned to exact Git commit SHAs
            with timestamps, source URLs, and SHA-256 content hashes.
          </p>
        </article>
        <article className="feature-card">
          <svg
            width="18"
            height="18"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.6"
            strokeLinecap="round"
            strokeLinejoin="round"
            aria-hidden="true"
            className="feature-icon"
          >
            <rect x="3" y="4" width="18" height="16" rx="2" />
            <path d="M3 10h18M9 4v16" />
          </svg>
          <h3>Declared vs. verified</h3>
          <p>
            Evaluate npm semver ranges separately from runtime compatibility so
            range satisfaction is never mistaken for test proof.
          </p>
        </article>
        <article className="feature-card">
          <svg
            width="18"
            height="18"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.6"
            strokeLinecap="round"
            strokeLinejoin="round"
            aria-hidden="true"
            className="feature-icon"
          >
            <path d="M12 3l8 4v6c0 5-3.5 8.5-8 10-4.5-1.5-8-5-8-10V7l8-4z" />
          </svg>
          <h3>Isolated experiments</h3>
          <p>
            Run approval-gated baseline and candidate checks inside fail-closed
            Docker or Podman containers with strict resource limits.
          </p>
        </article>
      </section>

      {/* Compact workflow strip */}
      <section className="workflow-strip" aria-label="Investigation workflow">
        <div className="workflow-step">
          <span className="workflow-num">01</span>
          <strong>Search package</strong>
          <span>Load real npm releases & dates</span>
        </div>
        <div className="workflow-step">
          <span className="workflow-num">02</span>
          <strong>Trace commits</strong>
          <span>Pin exact historical manifests</span>
        </div>
        <div className="workflow-step">
          <span className="workflow-num">03</span>
          <strong>Compare ranges</strong>
          <span>Export matrix & evidence CSV</span>
        </div>
        <div className="workflow-step">
          <span className="workflow-num">04</span>
          <strong>Save & inspect</strong>
          <span>Metrics, graph & local JSON</span>
        </div>
      </section>
    </div>
  );
}
