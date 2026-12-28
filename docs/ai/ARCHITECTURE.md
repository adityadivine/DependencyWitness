# Local AI, RAG, and Agentic Investigation Architecture

Status: M10 foundation implemented (`feat/m10-local-ai-foundation`). M11–M16 planned.

## Principles
- **Optional**: Deterministic DependencyWitness features (M00–M09) work without installing the `ai` extra or running Ollama.
- **Zero recurring cost**: Loopback Ollama, local Sentence Transformers (`all-MiniLM-L6-v2`), FAISS, and SQLite FTS5. No paid API keys, cloud inference, or LangSmith telemetry.
- **Evidence-driven**: AI retrieves, compares, summarizes, and explains evidence. Only the deterministic compatibility engine assigns verified compatibility classifications.
- **Fail-closed security**: Loopback-only endpoints, read-only tools by default, no auto-downloading models without explicit user opt-in (`allow_model_download=True` / `DW_AI_ALLOW_MODEL_DOWNLOAD=1`).

## M10 Modules
- `engine/src/dependencywitness/ai/config.py`: `AIConfig` defaults and loopback URL validation.
- `engine/src/dependencywitness/ai/exceptions.py`: explicit AI exception hierarchy.
- `engine/src/dependencywitness/ai/models/provider.py`: provider-agnostic `LLMProvider` protocol.
- `engine/src/dependencywitness/ai/models/ollama.py`: bounded loopback HTTP adapter for Ollama.
- `engine/src/dependencywitness/ai/models/embeddings.py`: lazy `SentenceTransformerEmbeddings` (download-gated) and `LocalHashEmbeddings` (offline unit-test vectorizer, clearly non-semantic).
- `engine/src/dependencywitness/ai/storage/indexes.py`: versioned SQLite metadata store and FTS5 capability probe.
- `engine/src/dependencywitness/ai/indexing/vector_store.py`: optional `FaissVectorStore` and zero-dependency `LocalVectorStore`.
- CLI: `dependencywitness ai doctor` and `dependencywitness ai models`.
