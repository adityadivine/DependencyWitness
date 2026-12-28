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

DependencyWitness is implementing its first functional milestone: npm package and release exploration. Historical repository analysis remains planned.

Development will follow a structured milestone based roadmap, with an emphasis on correctness, maintainability, security, accessibility, and reproducibility.

## License

This project is licensed under the MIT License.

## Author

Aditya Raj

[GitHub](https://github.com/adityadivine) · [Email](mailto:aditya.swe.work@gmail.com)

## Development setup

Package explorer preview: search an npm package, inspect release dates, filter versions, and replay the most recent cached snapshot when the registry is unavailable. Historical repository analysis is not implemented yet.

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
