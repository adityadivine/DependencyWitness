# DependencyWitness Comprehensive Audit Report

Date: 2026-12-28  
Branch: `audit/m17-comprehensive-review` (base: `origin/main` at `6539f61`)  
Scope: Independent code-level review of M00–M16, PR #21–#24, core platform, AI/RAG/agentic subsystem, FastAPI service, frontend, security, accessibility, tests, and licensing.

## Executive Summary

DependencyWitness has a **strong, genuinely verified core platform (M00–M09)** — including live Docker Desktop verification of M07 isolation (`Docker Engine 29.10.2`, `node:22-alpine`) and removal of `jsonschema[format]` GPLv3+/MPL-2.0 transitive dependencies.

However, the **AI subsystem (M10–M16)** is honestly characterized as a **clean, well-tested architectural foundation with working local CLI/SQLite/FTS5/hybrid-RRF functionality — NOT a completed LangChain/LangGraph/React AI product**. Several claimed integrations remain optional-only or unimplemented in the UI.

## Baseline Verification (Pre-Remediation)
- `uv --directory engine run ruff check src tests`: `All checks passed!`
- `uv --directory engine run pytest -q`: `109 passed in 37.60s`
- `pnpm.cmd check`: ESLint passed, `tsc --noEmit` passed, Vitest `12 passed (64 tests)`, Vite build succeeded (`index-BjvtIbee.css` 24.63 kB, `index-BcOZ0_Yp.js` 487.32 kB)
- `ollama`: not installed on this Windows host (`ENVIRONMENT_BLOCKED` for live LLM inference)
- `research` subagents hit quota limit (`RESOURCE_EXHAUSTED`); audit performed directly against source files.

## Findings Summary

| ID | Severity | Area | Status | Summary |
| --- | --- | --- | --- | --- |
| AUDIT-001 | HIGH | AI Storage | FIXED | SQLite connections in `ai/storage/*.py`, `keyword_store.py`, and `index_manager.py` were not closed with `contextlib.closing()`, leaking file handles on Windows. |
| AUDIT-002 | HIGH | Local API Security | FIXED | `api/app.py` relied only on `Content-Length` (bypassable via chunked transfer) and lacked `Host` header validation against DNS rebinding. |
| AUDIT-003 | HIGH | AI Frontend | OPEN (Documented) | Only `apps/web/src/features/ai/types.ts` and `client.ts` exist; no full React `#/ai` assistant workspace is wired into navigation. |
| AUDIT-004 | HIGH | API Streaming | FIXED | `format_sse_event` and `parseSSEFrames` existed without an SSE route; added `POST /api/v1/investigations/stream`. Note: currently buffers step events until completion rather than yielding across threads. |
| AUDIT-005 | HIGH | AI Stack Fidelity | OPEN (Documented) | `langchain-core`, `langgraph`, `sentence-transformers`, and `faiss-cpu` are in `[project.optional-dependencies].ai` only; default execution paths use custom Python orchestrators, `LocalHashEmbeddings`, and `LocalVectorStore`. |
| AUDIT-006 | MEDIUM | RAG Correctness | FIXED | `IndexManager.search()` and `index_documents()` did not reject embedding model/dimension mismatches against existing index metadata. |
| AUDIT-007 | MEDIUM | Local Git History | FIXED | `history.py` did not catch `ValueError` on `cat-file -s` parsing or re-verify `len(raw) <= MAX_BYTES` after reading the blob. |
| AUDIT-008 | LOW | Uncommitted Local Work | PRESERVED | `SiteHeader.tsx` navbar scroll-to-top tweak remains uncommitted in the local workspace. |

## Detailed Reports
- [REQUIREMENTS_TRACEABILITY.md](REQUIREMENTS_TRACEABILITY.md)
- [SECURITY_FINDINGS.md](SECURITY_FINDINGS.md)
- [AI_IMPLEMENTATION_GAPS.md](AI_IMPLEMENTATION_GAPS.md)
- [TEST_COVERAGE_REPORT.md](TEST_COVERAGE_REPORT.md)
- [PERFORMANCE_REPORT.md](PERFORMANCE_REPORT.md)
- [ACCESSIBILITY_REPORT.md](ACCESSIBILITY_REPORT.md)
- [REMEDIATION_PLAN.md](REMEDIATION_PLAN.md)
- [RELEASE_READINESS.md](RELEASE_READINESS.md)
