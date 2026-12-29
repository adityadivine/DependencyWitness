import { SiteFooter } from './SiteFooter';
import { SiteHeader } from './SiteHeader';

export function AboutPage() {
  return (
    <>
      <SiteHeader active="about" />
      <main className="shell">
        <div className="intro">
          <h1>About DependencyWitness</h1>
          <p>
            An open-source, evidence-backed workbench for investigating npm
            package histories, exact Git dependency declarations, and runtime
            compatibility.
          </p>
        </div>

        <section className="panel" aria-label="Mission">
          <h2 style={{ marginTop: 0 }}>Why we built it</h2>
          <p>
            Upgrading dependencies should rely on recorded evidence rather than
            guesswork. DependencyWitness connects published npm release
            metadata, pinned GitHub commit snapshots, npm semantic version
            checks, and optional isolated container experiments into portable,
            schema-validated investigations.
          </p>
          <p className="source">
            Core principle: declared version range satisfaction is always kept
            separate from experimentally verified runtime compatibility.
          </p>
        </section>

        <section className="panel" aria-label="Architecture and license">
          <h2 style={{ marginTop: 0 }}>Architecture &amp; open source</h2>
          <ul>
            <li>
              <strong>Zero mandatory cloud:</strong> The web app runs completely
              in the browser with IndexedDB persistence and zero telemetry.
            </li>
            <li>
              <strong>Optional local engine:</strong> Python CLI tools add local
              Git history exports, Docker/Podman isolated experiments, and
              optional loopback-only AI/RAG investigation workflows.
            </li>
            <li>
              <strong>License:</strong> Released under the MIT License. Source
              code is available on{' '}
              <a
                href="https://github.com/adityadivine/DependencyWitness"
                target="_blank"
                rel="noopener noreferrer"
              >
                GitHub
              </a>
              .
            </li>
          </ul>
          <div className="controls-row" style={{ marginTop: 14 }}>
            <a href="#/docs" className="btn-secondary nav-link">
              Read documentation
            </a>
            <a href="#/contact" className="btn-secondary nav-link">
              Contact us
            </a>
          </div>
        </section>

        <SiteFooter />
      </main>
    </>
  );
}
