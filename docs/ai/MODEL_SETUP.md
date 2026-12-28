# Local AI Model Setup

The AI engine is optional. Deterministic commands work without installing extra packages.

## Install optional AI dependencies
```sh
cd engine
uv sync --extra ai
```

## Verify environment
```sh
uv run dependencywitness ai doctor
```
Pass `--strict` to exit non-zero when optional packages or a local Ollama server are missing.

## Configure Ollama (loopback only)
1. Install Ollama locally and ensure it listens on `http://127.0.0.1:11434`.
2. Explicitly pull a locally licensed model of your choice (DependencyWitness never downloads models automatically).
3. List installed models:
   ```sh
   uv run dependencywitness ai models
   ```

## Environment overrides
| Variable | Default | Purpose |
| --- | --- | --- |
| `DW_AI_OLLAMA_URL` | `http://127.0.0.1:11434` | Loopback-only Ollama base URL |
| `DW_AI_CHAT_MODEL` | unset | Preferred local chat model |
| `DW_AI_EMBEDDING_MODEL` | `all-MiniLM-L6-v2` | Sentence Transformers embedding model |
| `DW_AI_INDEX_DIR` | `.dependencywitness-ai` | Local index storage directory |
| `DW_AI_ALLOW_MODEL_DOWNLOAD` | unset (`0`) | Set to `1` only to approve embedding model downloads |
