# AI Security Controls (M16)

- **Untrusted evidence boundary**: All retrieved text is wrapped in `<evidence untrusted="true">` delimiters with closing tags escaped.
- **No instruction execution**: System prompts forbid following commands embedded inside repository manifests, docs, commits, or logs.
- **Citation enforcement**: Every cited chunk/evidence ID is checked against retrieved evidence; fabricated IDs are stripped and recorded in `invalid_citations`.
- **Epistemic separation**: AI outputs are labeled `ai_interpretation`, `hypothesis`, or `ai_suggestion` — never `verified_compatible` or `verified_incompatible`.
- **Read-only agent tools**: Agent workflows expose only read-only retrieval tools; no arbitrary shell, filesystem, or network tools.
- **Loopback-only API**: FastAPI service binds only to loopback hosts (`127.0.0.1`, `localhost`, `::1`), requires constant-time Bearer session authentication, validates `Origin`, and enforces a 2 MiB request body limit.
- **Zero telemetry / opt-in downloads**: Hosted tracing is disabled by policy (`telemetry_enabled=False`) and embedding model downloads require explicit opt-in (`allow_model_download=True` / `DW_AI_ALLOW_MODEL_DOWNLOAD=1`).
