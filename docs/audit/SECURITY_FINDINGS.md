# Security Audit Findings

Date: 2026-12-28

## Fixed During This Audit

### AUDIT-001 (HIGH) — SQLite file-handle leaks in AI storage modules
- **Files**: `engine/src/dependencywitness/ai/storage/indexes.py`, `conversations.py`, `checkpoints.py`, `ai/indexing/keyword_store.py`, `ai/indexing/index_manager.py`
- **Issue**: `with sqlite3.connect(...) as conn:` commits/rolls back transactions but does not close handles, causing Windows file-lock exhaustion and leftover `dw-ai-eval-*` temp directories.
- **Remediation**: Wrapped every connection in `contextlib.closing(...)`, matching M06 `storage.py`.

### AUDIT-002 (HIGH) — DNS rebinding (`Host` header) & chunked body-size bypass
- **Files**: `engine/src/dependencywitness/api/security.py`, `engine/src/dependencywitness/api/app.py`
- **Issue**: `require_auth()` validated `Origin` and `Content-Length` only; chunked transfer requests without `Content-Length` could bypass the 2 MiB limit, and non-loopback `Host` headers were not rejected.
- **Remediation**: Added `validate_host_header()` (enforcing loopback-only `Host` headers) and `read_bounded_json()` enforcing the actual byte length (`<= 2 MiB`) after reading the body.

### AUDIT-006 (MEDIUM) — Silent embedding model/dimension mismatch on search/update
- **Files**: `engine/src/dependencywitness/ai/indexing/index_manager.py`
- **Issue**: Searching or appending to an existing index did not verify that the configured embedder's `model_name` and `dimension` matched the index metadata.
- **Remediation**: Added `_verify_model_match()` raising `IndexStorageError` on mismatch.

### AUDIT-007 (MEDIUM) — Missing defensive checks on `git cat-file -s` & blob length
- **Files**: `engine/src/dependencywitness/history.py`
- **Remediation**: Caught `ValueError` on size parsing and re-checked `len(raw) > MAX_BYTES` after reading the blob.

## Verified Strong Controls
- M07 Docker isolation verified live (`--user 65532:65532`, `--cap-drop=ALL`, `--security-opt=no-new-privileges:true`, `--read-only`, `--network=none`, cgroup CPU/memory/PIDs limits, timeout, cleanup).
- Core Python engine no longer depends on GPLv3+ `rfc3987` or MPL-2.0 `fqdn` (`jsonschema[format]` removed in PR #21).
- Zero occurrences of `dangerouslySetInnerHTML`, `eval(`, or `new Function` in `apps/web/src`.
- CSV formula injection (`=`, `+`, `-`, `@`) escaped and tested.
- FTS5 queries sanitized via token allowlist + double-quoting (no raw MATCH injection).
- Prompt framing escapes closing `</evidence>` tags and validates cited IDs.

## Open Security / Design Notes
- `AUDIT-004` note: `POST /api/v1/investigations/stream` currently emits buffered frames after `run_investigation()` finishes; true live queue-based incremental streaming requires a background worker thread.
- `LocalAIClient` keeps session tokens in memory only; never persist to `localStorage`.
- Live penetration testing against a running FastAPI server with `--extra ai` installed remains recommended before exposing even on loopback to untrusted browser tabs.
