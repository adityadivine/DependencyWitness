# Remediation Plan

Date: 2026-12-28

## Completed in `audit/m17-comprehensive-review`
- **AUDIT-001 (HIGH)**: Closed all SQLite connections in `ai/storage/*.py`, `keyword_store.py`, and `index_manager.py` via `contextlib.closing(...)`.
- **AUDIT-002 (HIGH)**: Added `validate_host_header()` (DNS rebinding protection) and `read_bounded_json()` (true 2 MiB body cap regardless of `Content-Length`) in `api/security.py` and `api/app.py`.
- **AUDIT-004 (HIGH)**: Added `POST /api/v1/investigations/stream` SSE endpoint.
- **AUDIT-006 (MEDIUM)**: Added `_verify_model_match()` in `IndexManager` to reject embedding model/dimension mismatches.
- **AUDIT-007 (MEDIUM)**: Hardened `history.py` `cat-file -s` parsing and post-read blob size check.

## Follow-Up Milestones (Post-Audit)
- **M18 (AI Stack Fidelity)**: Add optional `langchain-core` / `langgraph` adapter implementations behind `--extra ai` and run live tests against a real local Ollama model + `all-MiniLM-L6-v2` + `faiss-cpu`.
- **M19 (AI Product Completion)**: Implement the React `#/ai` assistant workspace (connection status, ephemeral session token, model selector, chat transcript, clickable citations, live SSE progress, approval/cancel controls) and wire raw repo/README/changelog/source-file ingestors.
- **M20 (Live Streaming & Release)**: Upgrade `/api/v1/investigations/stream` to yield live events across a worker queue (**done**); perform manual screen-reader walkthrough and enable GitHub Pages deployment when maintainer approves.
- **Completed in `feat/m20-ai-depth`**:
  - Live queue-based SSE streaming in `POST /api/v1/investigations/stream` (worker thread + `asyncio.Queue`, early cancel registration, disconnect cancellation, safe sentinel delivery).
  - Raw filesystem repository ingestion (`engine/src/dependencywitness/ai/ingestion/repository.py`) with CLI `ai index --repo` / `--path` support, symlink/traversal refusal, sensitive-file & build-dir exclusions, binary rejection, redaction, and byte/file caps.
  - Dedicated read-only domain tools (`search_compatibility_tool`, `search_git_history_tool`, `search_github_evidence_tool`, `evaluate_package_semver_tool`) wired into `run_investigation()` in `engine/src/dependencywitness/ai/agents/graph.py`.
