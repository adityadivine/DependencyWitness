# Test Coverage Report

Date: 2026-12-28

## Baseline Test Execution (Verified on this host)
- `uv --directory engine run ruff check src tests`: `All checks passed!`
- `uv --directory engine run pytest -q`: `109 passed in 37.60s`
- `pnpm.cmd check`: ESLint passed, `tsc --noEmit` passed, Vitest `12 passed (64 tests)`, Vite production build succeeded (`dist/assets/index-BjvtIbee.css` 24.63 kB, `dist/assets/index-BcOZ0_Yp.js` 487.32 kB).

## Genuine Integration Verification
- **Docker Desktop 29.10.2 (`node:22-alpine`)**: 16/16 `strict-v1` canary checks + 5/5 synthetic end-to-end scenarios (`compatible`, `candidate_incompatible`, `failed_baseline`, `timeout`, `cancelled`) passed in M07.
- **SQLite FTS5**: tested against real in-process SQLite FTS5 engine.
- **Local Git**: tested against real temporary Git repositories (`git init`, `git commit`, `git archive`, `git cat-file`).
- **Headless Chromium CI**: exercised on every PR (`browser` workflow) including `/DependencyWitness/` subpath routing and 390px mobile overflow assertions.

## Mocked / Double-Only Tests
- `OllamaProvider`: tested via mocked `urllib.request.urlopen` (Ollama not installed on this host).
- Embeddings: tested via `LocalHashEmbeddings` (deterministic non-semantic vectorizer).
- Vector store: tested via `LocalVectorStore` (JSON cosine store), not `faiss-cpu`.
- FastAPI routes: security helpers and missing-dependency refusal tested without installing `fastapi`/`uvicorn`.
