import { SiteFooter } from './SiteFooter';
import { SiteHeader } from './SiteHeader';

const SECTIONS: Array<{ id: string; title: string }> = [
  { id: 'docs-explorer', title: 'Package explorer' },
  { id: 'docs-history', title: 'Repository history' },
  { id: 'docs-matrix', title: 'Compatibility matrix' },
  { id: 'docs-investigations', title: 'Saved investigations' },
  { id: 'docs-graph', title: 'Analysis & graph' },
  { id: 'docs-engine', title: 'Local engine & experiments' },
  { id: 'docs-ai', title: 'AI assistant' },
  { id: 'docs-privacy', title: 'Privacy & accessibility' },
];

function scrollToSection(id: string) {
  const el = document.getElementById(id);
  if (!el) return;
  const reduced =
    window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false;
  el.scrollIntoView({ behavior: reduced ? 'auto' : 'smooth', block: 'start' });
}

export function DocsPage() {
  return (
    <>
      <SiteHeader active="docs" />
      <main className="shell">
        <div className="intro">
          <h1>Documentation</h1>
          <p>
            Guide to every feature in DependencyWitness, how each workflow
            works, and what its evidence boundaries are.
          </p>
        </div>

        <nav className="panel" aria-label="Documentation sections">
          <h2 style={{ marginTop: 0 }}>On this page</h2>
          <div className="controls-row">
            {SECTIONS.map((section) => (
              <button
                key={section.id}
                type="button"
                className="btn-secondary"
                onClick={() => scrollToSection(section.id)}
              >
                {section.title}
              </button>
            ))}
          </div>
        </nav>

        <section id="docs-explorer" className="panel" aria-label="Package explorer guide">
          <h2 style={{ marginTop: 0 }}>
            1. Package explorer <span className="wb-badge">Browser</span>
          </h2>
          <p>
            Inspect published npm release histories directly in the browser for
            both standard packages (<code>express</code>, <code>react</code>)
            and scoped packages (<code>@types/node</code>).
          </p>
          <ol>
            <li>
              Enter an npm package name on <a href="#/">Package explorer</a> (or
              click a quick-pick chip) and choose <strong>Explore package</strong>.
            </li>
            <li>
              Toggle <strong>Prereleases</strong> to include or hide
              prerelease tags, filter by substring, and sort by{' '}
              <strong>publish date</strong> or <strong>semantic version</strong>.
            </li>
            <li>
              Results paginate at 50 rows per page. If a request fails offline,
              DependencyWitness falls back to the last cached package snapshot
              and explicitly marks it as stale.
            </li>
          </ol>
        </section>

        <section id="docs-history" className="panel" aria-label="Repository history guide">
          <h2 style={{ marginTop: 0 }}>
            2. Historical repository analysis <span className="wb-badge">GitHub API</span>
          </h2>
          <p>
            Trace how real GitHub repositories declared a dependency across
            pinned commits on their default branch without executing any
            repository code.
          </p>
          <ol>
            <li>
              After loading a package, open the repository history section and
              add up to <strong>5 repositories</strong> (format{' '}
              <code>owner/repo</code>) with a shared manifest path (default{' '}
              <code>package.json</code>).
            </li>
            <li>
              Each run pins the default-branch <code>HEAD</code> SHA, fetches up
              to <strong>30 commits</strong> per repository, and records exact
              commit SHAs, timestamps, source URLs, and SHA-256 content hashes.
            </li>
            <li>
              Missing, malformed, or oversized manifests (&gt;1 MiB) are shown
              as explicit <strong>evidence gaps</strong> rather than skipped
              silently. Anonymous GitHub API requests are bounded and
              cancellable; use <strong>Continue history</strong> to load older
              pages within rate limits.
            </li>
          </ol>
        </section>

        <section id="docs-matrix" className="panel" aria-label="Compatibility matrix guide">
          <h2 style={{ marginTop: 0 }}>
            3. Declared compatibility matrix <span className="wb-badge">npm semver</span>
          </h2>
          <p>
            Evaluates manifest version ranges directly against candidate npm
            releases using npm-compatible semantic version rules. Dependency
            categories (<code>dependencies</code>,{' '}
            <code>devDependencies</code>, <code>peerDependencies</code>, etc.)
            remain separated.
          </p>
          <ul>
            <li>
              Filter rows by repository, release version, or finding status
              (compatible, incompatible, unsupported, not declared, or evidence
              gap).
            </li>
            <li>
              Select any cell/row to inspect its cited source snapshot and
              release record with full keyboard support.
            </li>
            <li>
              Export the filtered matrix as CSV. Spreadsheet formula prefixes
              are escaped automatically to prevent CSV injection.
            </li>
          </ul>
          <p className="source">
            Important: declared version range satisfaction does{' '}
            <strong>not</strong> prove runtime compatibility. It does not model
            lockfiles, transitive resolution, or runtime behavior.
          </p>
        </section>

        <section id="docs-investigations" className="panel" aria-label="Saved investigations guide">
          <h2 style={{ marginTop: 0 }}>
            4. Saved investigations <span className="wb-badge">IndexedDB</span>
          </h2>
          <p>
            Save filtered matrix results locally as schema-validated{' '}
            <code>investigation-v1</code> (<code>1.0.0</code>) JSON artifacts on{' '}
            <a href="#/investigations">Saved investigations</a>.
          </p>
          <ul>
            <li>
              <strong>Local library:</strong> Open, rename, or delete saved
              investigations (up to 25 investigations, 2 MiB and 3,000 findings
              per artifact).
            </li>
            <li>
              <strong>Import / export:</strong> Download JSON artifacts or
              import artifacts exported from another browser or the local Python
              engine. Every import is validated structurally against the
              canonical JSON Schema and semantically for evidence references.
            </li>
            <li>
              <strong>Example report:</strong> Open the labeled synthetic
              example to preview timelines, findings, and evidence links before
              running your own investigation.
            </li>
          </ul>
        </section>

        <section id="docs-graph" className="panel" aria-label="Analysis and relationship graph guide">
          <h2 style={{ marginTop: 0 }}>
            5. Migration analysis &amp; relationship graph{' '}
            <span className="wb-badge">Evidence-linked</span>
          </h2>
          <p>
            Saved investigation reports include chronological migration events,
            impact metrics, explicit uncertainty notes, and an interactive
            relationship graph.
          </p>
          <ul>
            <li>
              The SVG graph is bounded (up to 80 nodes / 160 edges) to keep
              rendering responsive.
            </li>
            <li>
              Nodes are keyboard-focusable (<code>tabindex=&quot;0&quot;</code>)
              and paired with an <strong>Accessible graph table</strong>{' '}
              alternative containing the same relationships.
            </li>
          </ul>
        </section>

        <section id="docs-engine" className="panel" aria-label="Local Python engine guide">
          <h2 style={{ marginTop: 0 }}>
            6. Local Python engine &amp; isolated experiments{' '}
            <span className="wb-badge">CLI · Docker/Podman</span>
          </h2>
          <p>
            Use the optional Python CLI for offline local Git history exports
            and opt-in isolated runtime compatibility experiments.
          </p>
          <code className="cli-cmd" style={{ marginBottom: 10 }}>
            cd engine &amp;&amp; uv sync &amp;&amp; uv run dependencywitness
            --help
          </code>
          <ul>
            <li>
              <strong>Local Git history export:</strong>{' '}
              <code>dependencywitness investigate</code> reads pinned commit
              history from a local repo and writes a validated{' '}
              <code>investigation-v1</code> JSON file (without leaking local
              paths or credentials).
            </li>
            <li>
              <strong>Isolated experiments:</strong>{' '}
              <code>experiment preflight</code>, <code>experiment plan</code>,
              and <code>experiment run</code> execute baseline vs candidate
              tests inside separate non-privileged Docker/Podman workspaces with
              verified resource limits, network restrictions, and explicit plan
              approval. Unrestricted host execution is never used as a fallback.
            </li>
          </ul>
        </section>

        <section id="docs-ai" className="panel" aria-label="AI investigation assistant guide">
          <h2 style={{ marginTop: 0 }}>
            7. AI investigation assistant <span className="wb-badge">Optional</span>
          </h2>
          <p>
            The <a href="#/ai">AI assistant</a> is an optional loopback-only RAG
            and multi-step investigation workspace powered by local Ollama
            models, SQLite FTS5, and local vector indexing. All deterministic
            features continue to work without AI.
          </p>
          <code className="cli-cmd" style={{ marginBottom: 10 }}>
            cd engine &amp;&amp; uv sync --extra ai &amp;&amp; uv run
            dependencywitness ai serve
          </code>
          <ol>
            <li>
              Index an investigation JSON artifact or bounded local repository:
              <code className="cli-cmd" style={{ marginTop: 6 }}>
                uv run dependencywitness ai index --artifact path/to/inv.json
              </code>
              <code className="cli-cmd" style={{ marginTop: 6 }}>
                uv run dependencywitness ai index --repo path/to/repo
              </code>
            </li>
            <li>
              Open <a href="#/ai">AI assistant</a>, paste the ephemeral bearer
              token printed by <code>ai serve</code> (kept in memory only), and
              click <strong>Check connection</strong>.
            </li>
            <li>
              Use <strong>Ask assistant</strong> for grounded Q&amp;A with
              validated citations and optional ISO-8601 historical cutoffs, or{' '}
              <strong>Run investigation</strong> to stream live SSE tool
              activity (<code>search_compatibility_tool</code>,{' '}
              <code>search_git_history_tool</code>,{' '}
              <code>search_github_evidence_tool</code>,{' '}
              <code>evaluate_package_semver_tool</code>).
            </li>
          </ol>
        </section>

        <section id="docs-privacy" className="panel" aria-label="Privacy and accessibility">
          <h2 style={{ marginTop: 0 }}>
            8. Privacy, theme &amp; accessibility
          </h2>
          <ul>
            <li>
              <strong>Zero telemetry:</strong> DependencyWitness sends no
              analytics or tracking data. Saved investigations live in your
              browser&apos;s IndexedDB, and AI session tokens stay in memory
              only.
            </li>
            <li>
              <strong>Light &amp; dark mode:</strong> Use the theme toggle in
              the top bar. Color tokens for both themes are verified in CI to
              meet WCAG AA 4.5:1 contrast.
            </li>
            <li>
              <strong>Keyboard &amp; motion:</strong> All controls support
              keyboard navigation, visible focus rings, ARIA live status
              regions, and <code>prefers-reduced-motion</code>.
            </li>
          </ul>
        </section>

        <SiteFooter />
      </main>
    </>
  );
}
