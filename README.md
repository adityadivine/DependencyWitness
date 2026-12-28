# DependencyWitness

> Every dependency has a history. Investigate its impact.

DependencyWitness is an open source software compatibility intelligence platform designed to investigate historical dependency evolution, breaking changes, migration patterns, and downstream compatibility across software repositories.

## Vision

Modern software relies heavily on external dependencies. However, understanding how dependency changes historically affected downstream projects remains a challenging task.

DependencyWitness aims to make software dependency history observable, explainable, and reproducible through evidence driven analysis.

## Planned Features

- Historical package and release exploration
- Repository dependency evolution tracking
- Interactive compatibility matrices
- Breaking change and migration analysis
- Downstream impact visualization
- Commit level evidence and provenance
- Reproducible compatibility experiments
- Dependency relationship graphs
- Investigation management and report generation
- Local AI assisted analysis and evidence retrieval

## Core Principles

- Evidence over assumptions
- Reproducibility over speculation
- Declared compatibility is not verified compatibility
- Privacy and security by design
- Zero mandatory recurring infrastructure costs
- Open source and transparent methodology

## Technology Stack

| Layer | Technologies |
|---|---|
| Frontend | React, TypeScript, Vite, Tailwind CSS, shadcn/ui |
| Visualization | Apache ECharts, Cytoscape.js |
| Analysis Engine | Python, Typer, Pydantic, Tree-sitter |
| Storage | IndexedDB, SQLite |
| Data Sources | GitHub API, npm Registry, Git History |
| Testing | Vitest, Playwright, Pytest |
| Automation | GitHub Actions |
| Deployment | GitHub Pages |

## Project Status

DependencyWitness supports npm package and release exploration. Browser investigations are implemented through M05; M06 local analysis is in development.

Development will follow a structured milestone based roadmap, with an emphasis on correctness, maintainability, security, accessibility, and reproducibility.

## License

This project is licensed under the MIT License.

## Author

Aditya Raj

[GitHub](https://github.com/adityadivine) · [Email](mailto:aditya.swe.work@gmail.com)

## Development setup

Search an npm package, inspect release dates, filter versions, and replay the most recent cached snapshot when the registry is unavailable. The repository history preview accepts up to five public GitHub repositories with a shared manifest path. Continue history to retrieve older commits or resume an interrupted batch. Changes to declared ranges are evidence about the manifest at those commits. Runtime compatibility requires separate testing.

Requirements: Node.js 22+, pnpm 10.12.1, Python 3.11+ and uv.

```sh
pnpm install
pnpm dev
pnpm check
```

Local engine:

```sh
cd engine
uv sync
uv run dependencywitness --help
uv run dependencywitness status
uv run pytest
```

The browser and CLI are independent. See `packages/contracts/README.md` for the interchange format and `docs/M00_ACCEPTANCE.md` for deferred verification gates. Do not execute third-party repositories through this foundation preview.

### Declared compatibility preview

After retrieving repository history, compare each manifest declaration with up to 20 matching npm releases. Filter by repository, version or finding, then select a cell to inspect the exact manifest commit and registry source. Export filtered results with the original range, source links, timestamps and manifest hash. The matrix evaluates declared npm ranges. Runtime compatibility requires separate tests.

### Local history investigation (M06 preview)

From the engine directory:

```sh
uv run dependencywitness investigate /path/to/local/repo express --output investigation.json --schema ../packages/contracts/schemas/investigation-v1.json
```

Import the JSON in Saved investigations. The output must not already exist. The reader pins HEAD, follows the selected manifest path (not renames), and does not execute project code. Local source URLs use the reserved .invalid domain and are identifiers, not public links. Candidate releases and runtime compatibility are not evaluated.

### Local investigation persistence

From the `engine` directory, store a previously exported investigation and restore it by its JSON `id`:

```sh
uv run dependencywitness store investigation.json investigations.sqlite --schema ../packages/contracts/schemas/investigation-v1.json
uv run dependencywitness restore investigations.sqlite INVESTIGATION_ID --output restored.json --schema ../packages/contracts/schemas/investigation-v1.json
```

Storage is local, optional, and does not overwrite existing investigation IDs or export files. Local evidence URLs use the reserved `.invalid` domain and are identifiers, not remotely accessible sources. History analysis does not execute repository code or evaluate runtime compatibility.

Local exports omit declarations outside a conservative numeric range character allowlist, including URL, file, Git, tag and named prerelease references. Such omissions are explicitly inconclusive. Snapshot truncation and shallow history are reported. Review artifacts before sharing: selected package names, relative manifest paths, commit identifiers and hashes remain visible.

### Isolated compatibility experiments (M07 local CLI)

Runtime experiments require a working local `docker` or `podman` runtime that passes the fail-closed `strict-v1` isolation preflight (`--user 65532:65532`, `--cap-drop=ALL`, `--security-opt=no-new-privileges:true`, `--read-only`, `--network=none`, cgroup CPU/memory/PIDs limits, timeout enforcement and verified cleanup). Host execution is never used as a fallback.

From the `engine` directory:

```sh
uv run dependencywitness experiment preflight --image node:22-slim
uv run dependencywitness experiment plan /path/to/local/repo demo-dep --baseline-version 1.0.0 --candidate-version 2.0.0 --commands commands.json --image node:22-slim --output plan.json
uv run dependencywitness experiment run plan.json --output experiment.json --schema ../packages/contracts/schemas/investigation-v1.json --approve <PLAN_DIGEST>
```

Approval is bound to the exact SHA-256 `planDigest`; any change to commands, limits, versions, manifest content or isolation descriptor invalidates approval. Failed baselines, timeouts, cancellations, infrastructure errors and cleanup failures are recorded as `inconclusive`. Results apply only to the tested revision, environment, dependency versions and approved commands.

### Migration metrics and relationship graph (M08)

Saved investigations and the synthetic example report display evidence-backed migration and impact metrics (separating declared range satisfaction from verified isolated experiments, with explicit uncertainty ratios and limitations), chronological declaration transitions, and a bounded directed relationship graph (`80` nodes / `160` edges max) paired with a keyboard-accessible table alternative. No schema changes or external visualization dependencies are required.

### Release readiness (M09)

See [docs/RELEASE_CHECKLIST.md](docs/RELEASE_CHECKLIST.md) for reproducible build commands, security and accessibility checks, known limitations, and the open third-party license review ([docs/LICENSE_AUDIT.md](docs/LICENSE_AUDIT.md)).
