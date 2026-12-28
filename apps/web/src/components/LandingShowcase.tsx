const QUICK_PACKAGES = ['express', 'react', 'vite', '@types/node', 'lodash'];

export function QuickPackages({
  onSelect,
}: {
  onSelect: (pkg: string) => void;
}) {
  return (
    <div className="quick-row" aria-label="Popular npm packages">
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

export function LandingShowcase({
  onSelectPackage,
}: {
  onSelectPackage: (pkg: string) => void;
}) {
  return (
    <div className="workbench-grid">
      {/* Real actionable entry points — zero fake filler */}
      <section className="workbench-card" aria-label="Quick start">
        <div className="wb-card-head">
          <span className="wb-label">Live npm Lookup</span>
          <span className="wb-badge">No key required</span>
        </div>
        <p className="wb-desc">
          Fetch real release history, publication dates, and prerelease tags
          directly from the npm registry, then trace GitHub manifests.
        </p>
        <div className="wb-actions">
          <button
            type="button"
            className="wb-action-row"
            onClick={() => onSelectPackage('express')}
          >
            <span className="wb-action-main">
              <code>express</code>
              <span className="wb-action-sub">4.x → 5.x major migration</span>
            </span>
            <span className="wb-arrow" aria-hidden="true">→</span>
          </button>
          <button
            type="button"
            className="wb-action-row"
            onClick={() => onSelectPackage('react')}
          >
            <span className="wb-action-main">
              <code>react</code>
              <span className="wb-action-sub">Release timeline & ranges</span>
            </span>
            <span className="wb-arrow" aria-hidden="true">→</span>
          </button>
          <button
            type="button"
            className="wb-action-row"
            onClick={() => onSelectPackage('vite')}
          >
            <span className="wb-action-main">
              <code>vite</code>
              <span className="wb-action-sub">Rapid minor & major cadence</span>
            </span>
            <span className="wb-arrow" aria-hidden="true">→</span>
          </button>
        </div>
      </section>

      <section className="workbench-card" aria-label="Investigations and reports">
        <div className="wb-card-head">
          <span className="wb-label">Investigations & Graph</span>
          <span className="wb-badge">IndexedDB</span>
        </div>
        <p className="wb-desc">
          Inspect saved compatibility reports, declared vs. verified metrics,
          migration transitions, and the interactive relationship graph.
        </p>
        <div className="wb-actions">
          <a href="#/investigations" className="wb-action-row">
            <span className="wb-action-main">
              <strong>Open saved investigations</strong>
              <span className="wb-action-sub">
                Manage local reports or import JSON artifacts
              </span>
            </span>
            <span className="wb-arrow" aria-hidden="true">→</span>
          </a>
          <a href="#/investigations" className="wb-action-row">
            <span className="wb-action-main">
              <strong>Inspect synthetic example report</strong>
              <span className="wb-action-sub">
                Metrics strip, timeline, and relationship graph
              </span>
            </span>
            <span className="wb-arrow" aria-hidden="true">→</span>
          </a>
        </div>
      </section>

      <section className="workbench-card wb-card-wide" aria-label="Local CLI engine">
        <div className="wb-card-head">
          <span className="wb-label">Local Engine & Isolated Verification</span>
          <span className="wb-badge">Python · Docker · Optional AI</span>
        </div>
        <div className="cli-strip">
          <div className="cli-item">
            <span className="cli-title">Analyze local Git history</span>
            <code className="cli-cmd">
              uv run dependencywitness investigate ./repo express --output out.json
            </code>
          </div>
          <div className="cli-item">
            <span className="cli-title">Verify container isolation</span>
            <code className="cli-cmd">
              uv run dependencywitness experiment preflight --image node:22-alpine
            </code>
          </div>
          <div className="cli-item">
            <span className="cli-title">Run local RAG / AI doctor</span>
            <code className="cli-cmd">
              uv run dependencywitness ai doctor
            </code>
          </div>
        </div>
      </section>
    </div>
  );
}
