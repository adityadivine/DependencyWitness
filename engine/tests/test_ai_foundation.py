import io
import json
import sys
import urllib.error
from pathlib import Path

import pytest
from typer.testing import CliRunner

from dependencywitness.ai.config import AIConfig, validate_loopback_url
from dependencywitness.ai.exceptions import (
    AIError,
    IndexStorageError,
    ModelDownloadDisallowedError,
    OptionalDependencyError,
    ProviderUnavailableError,
)
from dependencywitness.ai.indexing.vector_store import LocalVectorStore
from dependencywitness.ai.models.embeddings import (
    LocalHashEmbeddings,
    SentenceTransformerEmbeddings,
)
from dependencywitness.ai.models.ollama import OllamaProvider
from dependencywitness.ai.models.provider import GenerationRequest
from dependencywitness.ai.storage.indexes import IndexMetadataStore, supports_fts5
from dependencywitness.cli import app


class _FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()


def test_config_defaults_and_loopback_enforcement():
    cfg = AIConfig()
    assert cfg.ollama_base_url == "http://127.0.0.1:11434"
    assert cfg.embedding_model == "all-MiniLM-L6-v2"
    assert cfg.retrieved_chunks == 8
    assert cfg.max_candidates == 30
    assert cfg.agent_iterations == 6
    assert cfg.max_tool_calls == 12
    assert cfg.concurrent_investigations == 1
    assert cfg.allow_model_download is False
    assert cfg.telemetry_enabled is False

    assert validate_loopback_url("http://localhost:11434/") == "http://localhost:11434"
    assert validate_loopback_url("http://[::1]:11434") == "http://[::1]:11434"
    with pytest.raises(AIError, match="loopback"):
        validate_loopback_url("https://api.example.com")
    with pytest.raises(AIError, match="credentials"):
        validate_loopback_url("http://user:pass@127.0.0.1:11434")
    with pytest.raises(AIError, match="telemetry"):
        AIConfig(telemetry_enabled=True)


def test_ollama_provider_discovery_generation_and_errors(monkeypatch):
    def fake_urlopen(req, timeout=30):
        if req.full_url.endswith("/api/version"):
            return _FakeResponse(json.dumps({"version": "0.6.0"}).encode())
        if req.full_url.endswith("/api/tags"):
            return _FakeResponse(
                json.dumps(
                    {
                        "models": [
                            {
                                "name": "qwen2.5-coder:3b",
                                "size": 1234,
                                "details": {
                                    "family": "qwen2",
                                    "parameter_size": "3B",
                                    "quantization_level": "Q4_K_M",
                                },
                            }
                        ]
                    }
                ).encode()
            )
        if req.full_url.endswith("/api/generate"):
            return _FakeResponse(
                json.dumps(
                    {
                        "response": "Grounded answer.",
                        "done_reason": "stop",
                        "prompt_eval_count": 10,
                        "eval_count": 4,
                    }
                ).encode()
            )
        raise AssertionError(req.full_url)

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    provider = OllamaProvider("http://127.0.0.1:11434")
    assert provider.is_available() is True
    models = provider.list_models()
    assert len(models) == 1
    assert models[0].name == "qwen2.5-coder:3b"
    assert models[0].parameter_size == "3B"
    response = provider.generate(
        GenerationRequest(model="qwen2.5-coder:3b", prompt="hello")
    )
    assert response.text == "Grounded answer."
    assert response.eval_count == 4

    def offline(*args, **kwargs):
        raise urllib.error.URLError("connection refused")

    monkeypatch.setattr("urllib.request.urlopen", offline)
    assert provider.is_available() is False
    with pytest.raises(ProviderUnavailableError):
        provider.list_models()


def test_embeddings_refuse_auto_download_and_hash_fallback_is_deterministic(monkeypatch):
    emb = SentenceTransformerEmbeddings(allow_download=False)
    monkeypatch.setitem(sys.modules, "sentence_transformers", None)
    with pytest.raises(OptionalDependencyError, match="uv sync --extra ai"):
        emb.embed(["hello"])

    class _FakeSTModule:
        class SentenceTransformer:
            def __init__(self, name):
                raise AssertionError("should not download")

    monkeypatch.setitem(sys.modules, "sentence_transformers", _FakeSTModule)
    with pytest.raises(ModelDownloadDisallowedError, match="explicit user approval"):
        emb.embed(["hello"])

    fallback = LocalHashEmbeddings(dimension=32)
    v1 = fallback.embed(["express middleware migration"])
    v2 = fallback.embed(["express middleware migration"])
    assert v1 == v2
    assert len(v1[0]) == 32


def test_index_metadata_store_and_fts5(tmp_path: Path):
    assert isinstance(supports_fts5(), bool)
    store = IndexMetadataStore(tmp_path / "ai.sqlite")
    record = store.create_index("idx-1", "inv-1", "all-MiniLM-L6-v2", 384)
    assert record.chunk_count == 0
    with pytest.raises(IndexStorageError, match="already exists"):
        store.create_index("idx-1", "inv-1", "all-MiniLM-L6-v2", 384)
    count = store.upsert_chunks(
        "idx-1",
        [
            ("c1", "h1", "Express 5 router change", {"path": "CHANGELOG.md"}),
            ("c2", "h2", "Migration guide", {"path": "docs/migration.md"}),
        ],
    )
    assert count == 2
    fetched = store.get_index("idx-1")
    assert fetched is not None and fetched.chunk_count == 2
    assert len(store.list_indexes()) == 1
    assert store.delete_index("idx-1") is True
    assert store.get_index("idx-1") is None


def test_local_vector_store_persist_search_and_delete(tmp_path: Path):
    store = LocalVectorStore(dimension=3)
    store.add(["c1", "c2"], [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0]])
    assert len(store) == 2
    hits = store.search([0.9, 0.1, 0.0], top_k=2)
    assert [hit.chunk_id for hit in hits] == ["c1", "c2"]
    path = tmp_path / "vectors.json"
    store.save(path)
    reloaded = LocalVectorStore.load(path)
    assert len(reloaded) == 2
    reloaded.delete(["c1"])
    assert len(reloaded) == 1
    with pytest.raises(IndexStorageError, match="dimension mismatch"):
        reloaded.add(["bad"], [[1.0, 0.0]])


def test_cli_ai_doctor_and_models_when_offline(monkeypatch):
    def offline(*args, **kwargs):
        raise urllib.error.URLError("connection refused")

    monkeypatch.setattr("urllib.request.urlopen", offline)
    runner = CliRunner()
    doctor = runner.invoke(app, ["ai", "doctor"])
    assert doctor.exit_code == 0
    assert "Ollama server: unavailable" in doctor.stdout
    assert "SQLite FTS5:" in doctor.stdout
    strict = runner.invoke(app, ["ai", "doctor", "--strict"])
    assert strict.exit_code == 1
    models = runner.invoke(app, ["ai", "models"])
    assert models.exit_code == 1
    assert "unavailable" in models.output.lower()
