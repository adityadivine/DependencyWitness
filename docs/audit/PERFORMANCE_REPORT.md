# Performance Report

Date: 2026-12-28

## Measured Frontend Bundle (Vite production build)
- `dist/index.html`: `1.67 kB` (gzip `0.77 kB`)
- `dist/assets/index-BjvtIbee.css`: `24.63 kB` (gzip `5.32 kB`)
- `dist/assets/index-BcOZ0_Yp.js`: `487.32 kB` (gzip `148.74 kB`)

## Measured Test Runtime
- Vitest (12 files, 64 tests): `2.07s`
- Pytest (109 tests incl. synthetic Git repos): `37.60s`
- Vite build: `2.14s`

## Boundedness & Safeguards
- Relationship graph capped at `80` nodes / `160` edges with explicit truncation notices.
- Investigation artifacts capped at `2 MiB` (browser import/export, local API request body, SQLite storage).
- Manifest blobs capped at `1 MiB`; Git history snapshots capped at `30` per repository.
- AI defaults: `retrieved_chunks=8`, `max_candidates=30`, `agent_iterations=6`, `max_tool_calls=12`, `concurrent_investigations=1`, `investigation_timeout_seconds=180`, `max_indexed_chunks=10_000`.

## Not Yet Benchmarked
- Live `all-MiniLM-L6-v2` batch embedding latency.
- Live `faiss-cpu` query latency at 10,000 chunks.
- Live Ollama CPU/GPU token generation throughput.
