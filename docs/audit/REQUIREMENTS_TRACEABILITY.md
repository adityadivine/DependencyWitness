# Requirements Traceability Matrix

Date: 2026-12-28

Note: The full original chat prompt text for the expanded AI/RAG/Agentic specification is not stored verbatim in the repository; requirements below are traced against `PLAN.md`, `docs/IMPLEMENTATION_TASKS.md`, `docs/ARCHITECTURE.md`, `docs/SECURITY.md`, and `docs/ai/*.md`.

| ID | Requirement | Milestone | Files | Tests | Status | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| M01-T01 | Monorepo + Vite React TS build | M01 | `package.json`, `apps/web/package.json` | `pnpm check` | VERIFIED_COMPLETE | Locked installs & CI pass |
| M01-T02 | uv Python project + Typer CLI | M01 | `engine/pyproject.toml`, `cli.py` | `test_cli.py` | VERIFIED_COMPLETE | Editable CLI & locked uv |
| M01-T03 | Versioned JSON Schema contracts | M01 | `packages/contracts/schemas/investigation-v1.json`, `contracts.py`, `contracts.ts` | `test_contracts.py`, `contracts.test.ts` | VERIFIED_COMPLETE | Draft 2020-12 strict + stdlib format checker |
| M02-T01..03 | npm registry explorer, semver sort, offline cache | M02 | `registry.ts`, `releaseTools.ts`, `App.tsx` | `registry.test.ts`, `releaseTools.test.ts` | VERIFIED_COMPLETE | Live & offline replay verified |
| M03-T01..03 | GitHub exact-SHA manifest history | M03 | `github.ts`, `history.ts`, `RepositoryHistory.tsx` | `github.test.ts`, `history.test.ts` | VERIFIED_COMPLETE | Bounded pagination & SHA-256 |
| M04-T01..03 | Declared matrix, filters, escaped CSV | M04 | `compatibility.ts`, `CompatibilityMatrix.tsx` | `compatibility.test.ts`, `security.test.ts` | VERIFIED_COMPLETE | Formula injection escaped |
| M05-T01..04 | IndexedDB CRUD, import/export, timeline, static build | M05 | `investigationStore.ts`, `investigations.ts`, `InvestigationLibrary.tsx` | `investigations.test.ts`, browser CI | VERIFIED_COMPLETE | 2 MiB limit, subpath routing |
| M06-T01..02 | Local Git CLI analysis & SQLite store | M06 | `history.py`, `artifact.py`, `storage.py` | `test_history.py`, `test_storage.py`, `test_cli.py` | VERIFIED_COMPLETE | Hardened `cat-file -s` & blob size in AUDIT-007 |
| M07-T01..03 | Isolated baseline/candidate runtime experiments | M07 | `isolation.py`, `experiment.py`, `cli.py` | `test_isolation.py`, `test_experiment.py` | VERIFIED_COMPLETE | Live Docker 29.10.2 verified (16/16 canary + 5/5 scenarios) |
| M08-T01..02 | Migration metrics & bounded accessible graph | M08 | `analysis.ts`, `AnalysisPanel.tsx`, `RelationshipGraph.tsx` | `analysis.test.ts`, `accessibility.test.ts` | VERIFIED_COMPLETE | 80 nodes / 160 edges cap |
| M09-T01..02 | Security/a11y audit & release checklist | M09 | `security.test.ts`, `accessibility.test.ts`, `docs/RELEASE_CHECKLIST.md`, `THIRD_PARTY_NOTICES.md` | `security.test.ts`, `accessibility.test.ts` | VERIFIED_COMPLETE | GPLv3+/MPL-2.0 removed in PR #21 |
| M10-T01 | Optional AI deps, config, Ollama adapter | M10 | `ai/config.py`, `ai/models/ollama.py` | `test_ai_foundation.py` | PARTIALLY_IMPLEMENTED | Adapter works with mocks; live Ollama is ENVIRONMENT_BLOCKED |
| M10-T02 | Embeddings & vector storage | M10 | `ai/models/embeddings.py`, `ai/indexing/vector_store.py` | `test_ai_foundation.py` | PARTIALLY_IMPLEMENTED | `SentenceTransformerEmbeddings` & `FaissVectorStore` lazy-only; `LocalHashEmbeddings` tested |
| M11-T01 | Investigation ingestion, chunking, FTS5, hybrid RRF | M11 | `ai/ingestion/documents.py`, `ai/indexing/*.py`, `ai/retrieval/*.py` | `test_ai_rag.py` | VERIFIED_COMPLETE | Only `investigation-v1` artifacts ingested; raw repo/lockfile ingestors not yet added |
| M12-T01 | Grounded QA, citation validation, conversations | M12 | `ai/chains/question_answering.py`, `ai/storage/conversations.py` | `test_ai_qa.py` | PARTIALLY_IMPLEMENTED | Uses custom Python chain, not `langchain-core` Runnable pipeline; validates IDs, not semantic claim entailment |
| M13-T01 | Agentic investigation workflow & checkpoints | M13 | `ai/agents/graph.py`, `ai/agents/state.py`, `ai/storage/checkpoints.py` | `test_ai_agents.py` | PARTIALLY_IMPLEMENTED | Custom deterministic state machine, not compiled `langgraph.StateGraph`; read-only evidence tool only |
| M14-T01 | Loopback FastAPI service & TS client | M14 | `api/app.py`, `api/security.py`, `apps/web/src/features/ai/client.ts` | `test_ai_api.py`, `client.test.ts` | PARTIALLY_IMPLEMENTED | Security hardened (AUDIT-002) + SSE route added (AUDIT-004); full React `#/ai` page missing (AUDIT-003) |
| M15-T01 | Cross-repo RAG, failure & migration assistants | M15 | `ai/chains/summarization.py` | `test_ai_intelligence.py` | IMPLEMENTED_UNVERIFIED | Library helpers tested with mocks; not yet wired to dedicated CLI/UI routes |
| M16-T01 | Deterministic eval framework & security docs | M16 | `ai/evaluation/metrics.py`, `docs/ai/EVALUATION.md`, `docs/ai/SECURITY.md` | `test_ai_evaluation.py` | VERIFIED_COMPLETE | Synthetic benchmark only; no live model benchmark |
