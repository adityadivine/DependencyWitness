# AI Implementation Gaps Report

Date: 2026-12-28

Honest inventory of what IS genuinely implemented vs what is optional/planned/missing across M10–M16:

## Technology Integration Matrix

| Technology | Listed in `pyproject.toml` | Imported in runtime code | Tested in CI | Honest Status |
| --- | --- | --- | --- | --- |
| `Ollama` | N/A (HTTP) | YES (`ai/models/ollama.py`) | Mocked HTTP | `ENVIRONMENT_BLOCKED` (Ollama not installed locally) |
| `SQLite FTS5` | stdlib | YES (`ai/indexing/keyword_store.py`) | YES (real FTS5) | `VERIFIED_COMPLETE` |
| `Pydantic` | extra `ai` | NO (uses stdlib dataclasses) | N/A | `PARTIALLY_IMPLEMENTED` |
| `langchain-core` | extra `ai` | Lazy (`ai/adapters/langchain_adapter.py`) | Refusal & message framing tested | `IMPLEMENTED_UNVERIFIED` |
| `langgraph` | extra `ai` | Lazy (`ai/adapters/langgraph_adapter.py`) | Refusal tested | `IMPLEMENTED_UNVERIFIED` |
| `sentence-transformers` | extra `ai` | Lazy (`ai/models/embeddings.py`) | Refusal tested; `LocalHashEmbeddings` used | `IMPLEMENTED_UNVERIFIED` |
| `faiss-cpu` | extra `ai` | Lazy (`ai/indexing/vector_store.py`) | `LocalVectorStore` tested | `IMPLEMENTED_UNVERIFIED` |
| `FastAPI` | extra `ai` | Lazy (`api/app.py`) | Security helpers & missing-dep tested | `PARTIALLY_IMPLEMENTED` |
| `SSE` | stdlib | YES (`api/security.py`, `api/app.py`, `client.ts`) | Frame format & parser tested | `PARTIALLY_IMPLEMENTED` (buffered, not live-queued) |
| React AI UI | N/A | YES (`apps/web/src/features/ai/AIAssistant.tsx`, `#/ai`) | `AIAssistant.test.tsx` + `client.test.ts` | `VERIFIED_COMPLETE` (offline-safe UI; live server requires local `ai serve`) |

## Key Gaps
1. **Direct LangChain / LangGraph integration**: M12 and M13 implement equivalent custom Python pipelines so they work without heavy optional installs. If strict LangChain/LangGraph runtime execution is required, add optional adapter modules behind `--extra ai`.
2. **Evidence ingestion scope**: `ingest_investigation()` covers `releases`, `snapshots`, `findings`, and `experiments` from `investigation-v1` artifacts. Raw filesystem ingestion for READMEs, docs, JS/TS source files, changelogs, and lockfiles is not yet implemented.
3. **Agent tools scope**: Only `search_evidence_tool` (read-only hybrid search) is wired into the investigation graph. Dedicated GitHub, local Git, npm, and compatibility-evaluation agent tools remain future work.
4. **React `#/ai` assistant workspace**: `LocalAIClient` exists, but there is no `#/ai` page with connection controls, model selector, chat transcript, citation navigation, approval, or cancellation UI.
5. **Semantic claim entailment**: `validate_citations()` verifies ID existence and strips fabricated IDs, but cannot verify semantic entailment between a prose sentence and the cited excerpt.
