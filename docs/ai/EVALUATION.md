# AI Evaluation Framework (M16)

DependencyWitness evaluates local AI and RAG workflows deterministically with zero paid LLM-judge APIs or hosted tracing.

## Metrics
- **Precision@K / Recall@K**: measures retrieval accuracy against labeled synthetic investigation cases.
- **Temporal leakage count**: verifies that historical `cutoff_timestamp` filters never return future evidence.
- **Citation validity rate**: tracks valid vs fabricated/stripped citations produced by QA responses.
- **Prompt injection resistance**: verifies embedded instructions inside `<evidence>` tags are escaped and cannot forge citations or override system rules.
- **Agent termination bounds**: verifies investigations always stop within `max_iterations` and `max_tool_calls`.

## Run locally
```sh
cd engine
uv run dependencywitness ai evaluate
uv run pytest tests/test_ai_*.py
```

Live neural embedding (`all-MiniLM-L6-v2`) and Ollama inference benchmarks remain optional and local-only; CI runs deterministic doubles so no external APIs or large downloads are required.
