import json
import threading
from pathlib import Path

from typer.testing import CliRunner

from dependencywitness.ai.agents.graph import classify_query, run_investigation
from dependencywitness.ai.indexing.index_manager import IndexManager
from dependencywitness.ai.ingestion.documents import ingest_investigation
from dependencywitness.ai.models.embeddings import LocalHashEmbeddings
from dependencywitness.ai.models.provider import GenerationRequest, GenerationResponse
from dependencywitness.ai.storage.checkpoints import CheckpointStore
from dependencywitness.cli import app

FIXTURE = (
    Path(__file__).resolve().parents[2]
    / "packages/contracts/fixtures/valid-experiment.json"
)


class _MockProvider:
    name = "mock"

    def __init__(self, reply: str) -> None:
        self.reply = reply
        self.calls = 0

    def is_available(self) -> bool:
        return True

    def list_models(self):
        return []

    def generate(self, request: GenerationRequest) -> GenerationResponse:
        self.calls += 1
        return GenerationResponse(model=request.model, text=self.reply)


def _setup_index(tmp_path: Path):
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    embedder = LocalHashEmbeddings()
    manager = IndexManager(tmp_path / "ai-store", embedder)
    manager.index_documents(data["id"], data["id"], ingest_investigation(data))
    checkpoints = CheckpointStore(tmp_path / "ai-store" / "metadata.sqlite")
    return data["id"], manager, checkpoints


def test_deterministic_query_classification():
    assert classify_query("What version is tested?") == "simple"
    assert classify_query("Compare migration patterns across repositories") == "complex"


def test_complex_investigation_runs_bounded_steps_and_checkpoints(tmp_path: Path):
    index_id, manager, checkpoints = _setup_index(tmp_path)
    events: list[str] = []
    provider = _MockProvider(
        json.dumps(
            {
                "answer": "Experiment passed for candidate 2.0.0.",
                "citations": [],
                "limitations": [],
                "evidence_sufficient": False,
            }
        )
    )
    state = run_investigation(
        question="Compare the experiment failure and migration history",
        index_id=index_id,
        manager=manager,
        provider=provider,
        model="mock-local",
        checkpoint_store=checkpoints,
        on_event=lambda name, _p: events.append(name),
    )
    assert state.status == "completed"
    assert state.query_kind == "complex"
    assert "retrieve_findings" in state.completed_steps
    assert "retrieve_experiments" in state.completed_steps
    assert state.tool_calls <= state.max_tool_calls
    assert "investigation_started" in events
    assert "investigation_completed" in events
    loaded = checkpoints.load(state.investigation_id)
    assert loaded is not None and loaded.status == "completed"


def test_approval_gate_pauses_and_resumes_from_checkpoint(tmp_path: Path):
    index_id, manager, checkpoints = _setup_index(tmp_path)
    provider = _MockProvider(
        json.dumps(
            {
                "answer": "Approved answer.",
                "citations": [],
                "limitations": [],
                "evidence_sufficient": False,
            }
        )
    )
    paused = run_investigation(
        question="What happened?",
        index_id=index_id,
        manager=manager,
        provider=provider,
        model="mock-local",
        checkpoint_store=checkpoints,
        require_approval=True,
    )
    assert paused.status == "awaiting_approval"
    assert paused.pending_action is not None
    assert provider.calls == 0

    reloaded = checkpoints.load(paused.investigation_id)
    assert reloaded is not None
    resumed = run_investigation(
        question=reloaded.question,
        index_id=reloaded.index_id,
        manager=manager,
        provider=provider,
        model="mock-local",
        checkpoint_store=checkpoints,
        state=reloaded,
        require_approval=True,
        approved=True,
    )
    assert resumed.status == "completed"
    assert provider.calls == 1


def test_cancelled_investigation_stops_and_persists_status(tmp_path: Path):
    index_id, manager, checkpoints = _setup_index(tmp_path)
    cancel = threading.Event()
    cancel.set()
    provider = _MockProvider("{}")
    state = run_investigation(
        question="Compare migration history",
        index_id=index_id,
        manager=manager,
        provider=provider,
        model="mock-local",
        checkpoint_store=checkpoints,
        cancel_event=cancel,
    )
    assert state.status == "cancelled"
    assert provider.calls == 0
    assert checkpoints.load(state.investigation_id) is not None


def test_cli_ai_investigate_end_to_end(tmp_path: Path, monkeypatch):
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    runner = CliRunner()
    idx_dir = tmp_path / "ai-store"
    assert (
        runner.invoke(
            app,
            [
                "ai", "index",
                "--artifact", str(FIXTURE),
                "--index-dir", str(idx_dir),
                "--use-hash-fallback",
            ],
        ).exit_code
        == 0
    )
    monkeypatch.setattr(
        "dependencywitness.ai.models.ollama.OllamaProvider.generate",
        lambda self, req: GenerationResponse(
            model=req.model,
            text=json.dumps(
                {
                    "answer": "Verified compatible in isolated test.",
                    "citations": [],
                    "limitations": [],
                    "evidence_sufficient": False,
                }
            ),
        ),
    )
    res = runner.invoke(
        app,
        [
            "ai", "investigate",
            "--index-id", data["id"],
            "--question", "Compare baseline and candidate migration results",
            "--model", "mock-local",
            "--index-dir", str(idx_dir),
            "--use-hash-fallback",
        ],
    )
    assert res.exit_code == 0, res.output
    payload = json.loads(res.stdout)
    assert payload["status"] == "completed"
    assert payload["query_kind"] == "complex"
