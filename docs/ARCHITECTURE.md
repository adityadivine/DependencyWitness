# Architecture

Proposed architecture, M00. No implementation yet.

## Boundaries
Static React/Vite application owns presentation, npm/GitHub retrieval, IndexedDB and investigation management. Python CLI owns local Git history and explicitly approved isolated experiments. Versioned JSON Schema artifacts connect both; neither requires the other at runtime.

## Data flow
Package search -> release metadata -> selected repositories -> path-specific commit history -> exact SHA manifest snapshots -> npm range evaluation -> compatibility findings -> evidence panel and export.

Use GitHub contents API ref=<commit SHA> (https://docs.github.com/en/rest/repos/contents). Record repository identity, commit SHA, path, content hash, retrieval timestamp and source URL. Bound manifest bytes to 1 MiB initially. Missing or invalid files produce explicit limitations. Never substitute current branch content for missing historical evidence.

## Contracts
Package, release, repository, snapshot, declaration, finding, evidence, investigation and experiment entities. Stable IDs, UTC timestamps, schema version and explicit provenance. Validate imports on both runtimes. Unknown schema versions fail clearly.

Declared compatibility is range satisfaction only. Verified compatibility requires a successful baseline and controlled candidate experiment. Installation, build and test failures remain separately classified. Failed baseline means inconclusive.

## Optional local AI layer (M10–M16)
Optional AI dependencies live under `[project.optional-dependencies].ai` in `engine/pyproject.toml`. Local inference (Ollama on loopback), embeddings (Sentence Transformers), FAISS vector storage, SQLite FTS5 keyword search, LangChain, and LangGraph stay strictly decoupled from the deterministic compatibility engine. See [docs/ai/ARCHITECTURE.md](ai/ARCHITECTURE.md).

## Delivery
M01 establishes pnpm workspace, uv project, contracts and CI. M02 delivers actual npm package exploration before historical analysis. Hash routing supports static Pages deployment. No required backend or paid inference.
