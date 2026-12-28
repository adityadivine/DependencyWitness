import json
import signal
import threading
from pathlib import Path
from typing import Annotated

import typer

app = typer.Typer(help="DependencyWitness local analysis engine.", no_args_is_help=True)


@app.command()
def version() -> None:
    """Print the installed engine version."""
    from importlib.metadata import version as installed_version

    typer.echo(installed_version("dependencywitness"))


@app.command()
def status() -> None:
    """Report the current engine capability."""
    typer.echo(
        "Local Git history analysis available; runtime experiments require explicit "
        "approval and a verified container isolation preflight."
    )


experiment_app = typer.Typer(
    help="Plan, approve and run isolated baseline/candidate compatibility experiments.",
    no_args_is_help=True,
)
app.add_typer(experiment_app, name="experiment")


@experiment_app.command("preflight")
def experiment_preflight(
    image: Annotated[str, typer.Option(help="Locally available container image with Node.js.")],
    runtime: Annotated[str, typer.Option(help="docker, podman or auto.")] = "auto",
    cpus: Annotated[float, typer.Option(min=0.25, max=8)] = 2.0,
    memory_mb: Annotated[int, typer.Option(min=128, max=8192)] = 2048,
    pids_limit: Annotated[int, typer.Option(min=16, max=1024)] = 256,
) -> None:
    """Verify container isolation by running bounded canary containers."""
    from dependencywitness.isolation import IsolationError, find_runtime, preflight

    try:
        selected = find_runtime(runtime)
        report = preflight(
            selected, image, cpus=cpus, memory_mb=memory_mb, pids_limit=pids_limit
        )
    except IsolationError as exc:
        typer.echo(f"Isolation preflight failed: {exc}", err=True)
        raise typer.Exit(1) from exc
    descriptor = report.descriptor
    typer.echo(
        "Isolation preflight verified: "
        f"{descriptor['runtime']} {descriptor['runtimeVersion']}, "
        f"image {descriptor['imageDigest']}, checks={len(report.checks)}."
    )


@experiment_app.command("plan")
def experiment_plan(
    repository: Path,
    package: str,
    output: Annotated[Path, typer.Option(help="New JSON experiment plan file.")],
    baseline_version: Annotated[
        str, typer.Option("--baseline-version", help="Exact baseline semantic version.")
    ],
    candidate_version: Annotated[
        str, typer.Option("--candidate-version", help="Exact candidate semantic version.")
    ],
    commands: Annotated[
        Path, typer.Option(help="JSON file containing the approved command list.")
    ],
    image: Annotated[str, typer.Option(help="Locally available container image with Node.js.")],
    manifest: Annotated[str, typer.Option(help="Repository-relative manifest path.")] = "package.json",
    revision: Annotated[
        str, typer.Option(help="HEAD or a full 40-character commit SHA.")
    ] = "HEAD",
    runtime: Annotated[str, typer.Option(help="docker, podman or auto.")] = "auto",
    cpus: Annotated[float, typer.Option(min=0.25, max=8)] = 2.0,
    memory_mb: Annotated[int, typer.Option(min=128, max=8192)] = 2048,
    pids_limit: Annotated[int, typer.Option(min=16, max=1024)] = 256,
    command_timeout: Annotated[int, typer.Option(min=1, max=300)] = 300,
    workspace_max_bytes: Annotated[
        int, typer.Option(min=1024 * 1024, max=512 * 1024 * 1024)
    ] = 128 * 1024 * 1024,
    max_output_bytes: Annotated[int, typer.Option(min=1024, max=65536)] = 8192,
    enable_lifecycle_scripts: Annotated[bool, typer.Option()] = False,
) -> None:
    """Create and preflight a specific plan; approval happens only at run time."""
    from dependencywitness.experiment import (
        MAX_COMMANDS_BYTES,
        ExperimentError,
        PlanError,
        build_plan,
        write_plan,
    )
    from dependencywitness.isolation import IsolationError

    try:
        with commands.open("rb") as stream:
            payload = stream.read(MAX_COMMANDS_BYTES + 1)
        if len(payload) > MAX_COMMANDS_BYTES:
            raise PlanError("Commands file exceeds 256 KiB.")
        command_list = json.loads(payload)
        limits = {
            "cpus": cpus,
            "memoryMb": memory_mb,
            "pidsLimit": pids_limit,
            "commandTimeoutSeconds": command_timeout,
            "workspaceMaxBytes": workspace_max_bytes,
            "maxOutputBytes": max_output_bytes,
            "concurrency": 1,
            "lifecycleScripts": "enabled" if enable_lifecycle_scripts else "disabled",
        }
        plan = build_plan(
            repository, package, baseline_version, candidate_version,
            command_list, limits, image, manifest=manifest, revision=revision,
            runtime_choice=runtime,
        )
        write_plan(output, plan)
    except IsolationError as exc:
        typer.echo(f"Experiment plan failed: {exc}", err=True)
        raise typer.Exit(1) from exc
    except (ExperimentError, OSError, ValueError, RecursionError) as exc:
        message = str(exc) if isinstance(exc, ExperimentError) else type(exc).__name__
        typer.echo(f"Experiment plan failed: {message}", err=True)
        raise typer.Exit(1) from exc
    typer.echo(f"Experiment plan written. Approve with --approve {plan['planDigest']}")


@experiment_app.command("run")
def experiment_run(
    plan: Path,
    output: Annotated[Path, typer.Option(help="New investigation JSON output file.")],
    schema: Annotated[Path, typer.Option(help="Canonical investigation-v1.json schema.")],
    approve: Annotated[
        str | None,
        typer.Option(help="Exact plan digest displayed by plan; proves deliberate approval."),
    ] = None,
) -> None:
    """Run an approved plan in isolated baseline/candidate workspaces."""
    from jsonschema import ValidationError

    from dependencywitness.contracts import (
        check_historical_references,
        validate_investigation,
    )
    from dependencywitness.experiment import (
        MAX_ARTIFACT_BYTES,
        ExperimentError,
        load_plan,
        run_plan,
    )
    from dependencywitness.isolation import IsolationError

    cancel_event = threading.Event()
    previous: dict[int, object] = {}

    def request_cancel(_signum: int, _frame: object) -> None:
        cancel_event.set()

    try:
        for signum in (signal.SIGINT, signal.SIGTERM):
            try:
                previous[signum] = signal.signal(signum, request_cancel)
            except (OSError, ValueError):
                continue
        plan_data = load_plan(plan)
        data = run_plan(plan_data, approve, cancel_event=cancel_event)
        validate_investigation(data, json.loads(schema.read_text(encoding="utf-8")))
        errors = check_historical_references(data)
        if errors:
            raise ExperimentError("Experiment artifact contains invalid references.")
        encoded = json.dumps(data, ensure_ascii=True, indent=2).encode("utf-8")
        if len(encoded) > MAX_ARTIFACT_BYTES:
            raise ExperimentError("Experiment artifact exceeds browser import limit.")
        with output.open("xb") as stream:
            stream.write(encoded)
    except (IsolationError, ExperimentError) as exc:
        typer.echo(f"Experiment failed: {exc}", err=True)
        raise typer.Exit(1) from exc
    except (OSError, ValueError, RecursionError, ValidationError) as exc:
        typer.echo(f"Experiment failed: {type(exc).__name__}", err=True)
        raise typer.Exit(1) from exc
    finally:
        for signum, handler in previous.items():
            try:
                signal.signal(signum, handler)  # type: ignore[arg-type]
            except (OSError, ValueError):
                continue
    status = data["findings"][0]["status"]
    typer.echo(f"Experiment recorded: {status}.")


ai_app = typer.Typer(
    help="Optional local AI, RAG and agentic investigation commands (requires --extra ai).",
    no_args_is_help=True,
)
app.add_typer(ai_app, name="ai")

_OPTIONAL_AI_MODULES = (
    ("pydantic", "pydantic"),
    ("numpy", "numpy"),
    ("langchain_core", "langchain-core"),
    ("langgraph", "langgraph"),
    ("faiss", "faiss-cpu"),
    ("sentence_transformers", "sentence-transformers"),
    ("fastapi", "fastapi"),
    ("uvicorn", "uvicorn"),
)


@ai_app.command("doctor")
def ai_doctor(
    strict: Annotated[
        bool,
        typer.Option(help="Exit non-zero if optional AI packages or Ollama are unavailable."),
    ] = False,
) -> None:
    """Inspect local AI dependencies, SQLite FTS5 and Ollama availability."""
    import importlib.util

    from dependencywitness.ai.config import AIConfig
    from dependencywitness.ai.models.ollama import OllamaProvider
    from dependencywitness.ai.storage.indexes import supports_fts5

    config = AIConfig.from_env()
    missing: list[str] = []
    typer.echo(f"Index directory: {config.index_dir}")
    typer.echo(f"Ollama endpoint: {config.ollama_base_url}")
    typer.echo(f"Embedding model: {config.embedding_model} (auto-download={config.allow_model_download})")
    typer.echo(f"SQLite FTS5: {'available' if supports_fts5() else 'unavailable'}")
    for module_name, package_name in _OPTIONAL_AI_MODULES:
        present = importlib.util.find_spec(module_name) is not None
        typer.echo(f"  {package_name}: {'installed' if present else 'missing'}")
        if not present:
            missing.append(package_name)
    provider = OllamaProvider(
        config.ollama_base_url,
        timeout_seconds=min(config.request_timeout_seconds, 5),
        max_response_bytes=config.max_response_bytes,
    )
    ollama_ok = provider.is_available()
    typer.echo(f"Ollama server: {'reachable' if ollama_ok else 'unavailable'}")
    if ollama_ok:
        models = provider.list_models()
        typer.echo(f"Installed Ollama models: {len(models)}")
    if strict and (missing or not ollama_ok):
        raise typer.Exit(1)


@ai_app.command("models")
def ai_models() -> None:
    """List models installed in the configured loopback Ollama server."""
    from dependencywitness.ai.config import AIConfig
    from dependencywitness.ai.exceptions import ProviderUnavailableError
    from dependencywitness.ai.models.ollama import OllamaProvider

    config = AIConfig.from_env()
    provider = OllamaProvider(
        config.ollama_base_url,
        timeout_seconds=config.request_timeout_seconds,
        max_response_bytes=config.max_response_bytes,
    )
    try:
        models = provider.list_models()
    except ProviderUnavailableError as exc:
        typer.echo(f"Local AI models unavailable: {exc}", err=True)
        raise typer.Exit(1) from exc
    if not models:
        typer.echo("No models installed in Ollama.")
        return
    for model in models:
        size = f" ({model.parameter_size})" if model.parameter_size else ""
        typer.echo(f"{model.name}{size}")


@ai_app.command("index")
def ai_index(
    artifact: Annotated[Path | None, typer.Option(help="Validated investigation JSON artifact.")] = None,
    repo: Annotated[Path | None, typer.Option(help="Local repository directory to ingest safely.")] = None,
    path: Annotated[list[str] | None, typer.Option(help="Explicit relative file path(s) to include when using --repo.")] = None,
    index_id: Annotated[str | None, typer.Option(help="Index identifier (defaults to investigation id or repo name).")] = None,
    index_dir: Annotated[Path | None, typer.Option(help="Local directory for AI index storage.")] = None,
    max_files: Annotated[int, typer.Option(min=1, max=500)] = 100,
    use_hash_fallback: Annotated[
        bool,
        typer.Option(help="Use deterministic non-semantic hash vectorizer (offline testing only)."),
    ] = False,
) -> None:
    """Index an investigation artifact or bounded local repository into SQLite FTS5 and vector storage."""
    from dependencywitness.ai.config import AIConfig
    from dependencywitness.ai.exceptions import AIError
    from dependencywitness.ai.indexing.index_manager import IndexManager
    from dependencywitness.ai.ingestion.documents import (
        ingest_investigation,
        load_investigation_json,
    )
    from dependencywitness.ai.ingestion.repository import ingest_repository_files
    from dependencywitness.ai.models.embeddings import (
        LocalHashEmbeddings,
        SentenceTransformerEmbeddings,
    )

    if (artifact is None) == (repo is None):
        typer.echo("AI indexing failed: provide exactly one of --artifact or --repo.", err=True)
        raise typer.Exit(1)

    config = AIConfig.from_env()
    target_dir = index_dir or config.index_dir
    embedder = (
        LocalHashEmbeddings()
        if use_hash_fallback
        else SentenceTransformerEmbeddings(
            config.embedding_model,
            allow_download=config.allow_model_download,
            batch_size=config.embedding_batch_size,
        )
    )
    try:
        if artifact is not None:
            data = load_investigation_json(str(artifact))
            docs = ingest_investigation(data)
            resolved_id = index_id or str(data["id"])
            inv_id = str(data["id"])
        else:
            assert repo is not None
            resolved_id = index_id or repo.resolve().name
            inv_id = resolved_id
            docs = ingest_repository_files(
                repo,
                investigation_id=inv_id,
                selected_paths=path or None,
                max_files=max_files,
            )
        manager = IndexManager(target_dir, embedder)
        summary = manager.index_documents(
            resolved_id,
            inv_id,
            docs,
            max_chunks=config.max_indexed_chunks,
        )
    except (AIError, OSError, ValueError) as exc:
        typer.echo(f"AI indexing failed: {exc}", err=True)
        raise typer.Exit(1) from exc
    typer.echo(
        f"Indexed {summary.index_id}: docs={summary.documents_seen}, "
        f"embedded={summary.chunks_embedded}, skipped={summary.chunks_skipped_duplicate}, "
        f"total={summary.chunks_total}."
    )


@ai_app.command("search")
def ai_search(
    index_id: Annotated[str, typer.Option(help="Index identifier to search.")],
    query: Annotated[str, typer.Option(help="Search query.")],
    index_dir: Annotated[Path | None, typer.Option(help="Local directory for AI index storage.")] = None,
    cutoff: Annotated[str | None, typer.Option(help="ISO-8601 historical cutoff timestamp.")] = None,
    top_k: Annotated[int, typer.Option(min=1, max=50)] = 8,
    use_hash_fallback: Annotated[
        bool,
        typer.Option(help="Use deterministic non-semantic hash vectorizer (offline testing only)."),
    ] = False,
) -> None:
    """Run hybrid semantic + keyword (RRF) search over an indexed investigation."""
    from dependencywitness.ai.config import AIConfig
    from dependencywitness.ai.exceptions import AIError
    from dependencywitness.ai.indexing.index_manager import IndexManager
    from dependencywitness.ai.models.embeddings import (
        LocalHashEmbeddings,
        SentenceTransformerEmbeddings,
    )
    from dependencywitness.ai.retrieval.filters import RetrievalFilter

    config = AIConfig.from_env()
    target_dir = index_dir or config.index_dir
    embedder = (
        LocalHashEmbeddings()
        if use_hash_fallback
        else SentenceTransformerEmbeddings(
            config.embedding_model,
            allow_download=config.allow_model_download,
            batch_size=config.embedding_batch_size,
        )
    )
    try:
        manager = IndexManager(target_dir, embedder)
        hits = manager.search(
            index_id,
            query,
            top_k=top_k,
            max_candidates=config.max_candidates,
            retrieval_filter=RetrievalFilter(cutoff_timestamp=cutoff) if cutoff else None,
        )
    except (AIError, OSError, ValueError) as exc:
        typer.echo(f"AI search failed: {exc}", err=True)
        raise typer.Exit(1) from exc
    if not hits:
        typer.echo("No matching evidence found.")
        return
    for hit in hits:
        src = ",".join(hit.sources)
        typer.echo(f"[{hit.score:.4f}] ({src}) {hit.chunk_id}")
        typer.echo(f"  {hit.content.splitlines()[0][:140]}")


@ai_app.command("chat")
def ai_chat(
    index_id: Annotated[str, typer.Option(help="Index identifier to query.")],
    question: Annotated[str, typer.Option(help="Natural-language investigation question.")],
    model: Annotated[str | None, typer.Option(help="Installed Ollama model name.")] = None,
    index_dir: Annotated[Path | None, typer.Option(help="Local directory for AI index storage.")] = None,
    cutoff: Annotated[str | None, typer.Option(help="ISO-8601 historical cutoff timestamp.")] = None,
    conversation_id: Annotated[str | None, typer.Option(help="Existing conversation id to append to.")] = None,
    use_hash_fallback: Annotated[
        bool,
        typer.Option(help="Use deterministic non-semantic hash vectorizer (offline testing only)."),
    ] = False,
) -> None:
    """Answer a question strictly grounded in indexed evidence via local Ollama."""
    from dependencywitness.ai.chains.question_answering import build_rag_answer
    from dependencywitness.ai.config import AIConfig
    from dependencywitness.ai.exceptions import AIError
    from dependencywitness.ai.indexing.index_manager import IndexManager
    from dependencywitness.ai.models.embeddings import (
        LocalHashEmbeddings,
        SentenceTransformerEmbeddings,
    )
    from dependencywitness.ai.models.ollama import OllamaProvider
    from dependencywitness.ai.retrieval.filters import RetrievalFilter
    from dependencywitness.ai.storage.conversations import ConversationStore

    config = AIConfig.from_env()
    selected_model = model or config.chat_model
    if not selected_model:
        typer.echo(
            "AI chat failed: select a local Ollama model with --model or DW_AI_CHAT_MODEL.",
            err=True,
        )
        raise typer.Exit(1)
    target_dir = index_dir or config.index_dir
    embedder = (
        LocalHashEmbeddings()
        if use_hash_fallback
        else SentenceTransformerEmbeddings(
            config.embedding_model,
            allow_download=config.allow_model_download,
            batch_size=config.embedding_batch_size,
        )
    )
    provider = OllamaProvider(
        config.ollama_base_url,
        timeout_seconds=config.request_timeout_seconds,
        max_response_bytes=config.max_response_bytes,
    )
    try:
        manager = IndexManager(target_dir, embedder)
        hits = manager.search(
            index_id,
            question,
            top_k=config.retrieved_chunks,
            max_candidates=config.max_candidates,
            retrieval_filter=RetrievalFilter(cutoff_timestamp=cutoff) if cutoff else None,
        )
        answer = build_rag_answer(question, hits, provider, selected_model)
        store = ConversationStore(target_dir / "metadata.sqlite")
        cid = conversation_id
        if cid is None or store.get_conversation(cid) is None:
            record = store.create_conversation(index_id, question, conversation_id=cid)
            cid = record.conversation_id
        store.append_message(cid, "user", question)
        store.append_message(
            cid,
            "assistant",
            answer.answer,
            citations=[item.to_dict() for item in answer.citations],
        )
    except (AIError, OSError, ValueError) as exc:
        typer.echo(f"AI chat failed: {exc}", err=True)
        raise typer.Exit(1) from exc
    typer.echo(json.dumps({"conversation_id": cid, **answer.to_dict()}, indent=2))


@ai_app.command("investigate")
def ai_investigate(
    index_id: Annotated[str, typer.Option(help="Index identifier to investigate.")],
    question: Annotated[str, typer.Option(help="Complex research question.")],
    model: Annotated[str | None, typer.Option(help="Installed Ollama model name.")] = None,
    index_dir: Annotated[Path | None, typer.Option(help="Local directory for AI index storage.")] = None,
    cutoff: Annotated[str | None, typer.Option(help="ISO-8601 historical cutoff timestamp.")] = None,
    use_hash_fallback: Annotated[
        bool,
        typer.Option(help="Use deterministic non-semantic hash vectorizer (offline testing only)."),
    ] = False,
) -> None:
    """Run a bounded, checkpointed multi-step AI investigation."""
    from dependencywitness.ai.agents.graph import run_investigation
    from dependencywitness.ai.config import AIConfig
    from dependencywitness.ai.exceptions import AIError
    from dependencywitness.ai.indexing.index_manager import IndexManager
    from dependencywitness.ai.models.embeddings import (
        LocalHashEmbeddings,
        SentenceTransformerEmbeddings,
    )
    from dependencywitness.ai.models.ollama import OllamaProvider
    from dependencywitness.ai.storage.checkpoints import CheckpointStore

    config = AIConfig.from_env()
    selected_model = model or config.chat_model
    if not selected_model:
        typer.echo(
            "AI investigate failed: select a local Ollama model with --model or DW_AI_CHAT_MODEL.",
            err=True,
        )
        raise typer.Exit(1)
    target_dir = index_dir or config.index_dir
    embedder = (
        LocalHashEmbeddings()
        if use_hash_fallback
        else SentenceTransformerEmbeddings(
            config.embedding_model,
            allow_download=config.allow_model_download,
            batch_size=config.embedding_batch_size,
        )
    )
    provider = OllamaProvider(
        config.ollama_base_url,
        timeout_seconds=config.request_timeout_seconds,
        max_response_bytes=config.max_response_bytes,
    )
    try:
        manager = IndexManager(target_dir, embedder)
        checkpoints = CheckpointStore(target_dir / "metadata.sqlite")
        state = run_investigation(
            question=question,
            index_id=index_id,
            manager=manager,
            provider=provider,
            model=selected_model,
            checkpoint_store=checkpoints,
            cutoff_timestamp=cutoff,
            max_iterations=config.agent_iterations,
            max_tool_calls=config.max_tool_calls,
            top_k=config.retrieved_chunks,
        )
    except (AIError, OSError, ValueError) as exc:
        typer.echo(f"AI investigate failed: {exc}", err=True)
        raise typer.Exit(1) from exc
    typer.echo(json.dumps(state.to_dict(), indent=2))


@ai_app.command("serve")
def ai_serve(
    host: Annotated[str, typer.Option(help="Loopback bind host only.")] = "127.0.0.1",
    port: Annotated[int, typer.Option(min=1, max=65535)] = 8765,
    use_hash_fallback: Annotated[
        bool,
        typer.Option(help="Use deterministic non-semantic hash vectorizer (offline testing only)."),
    ] = False,
) -> None:
    """Start the optional loopback-only local FastAPI service for AI features."""
    from dependencywitness.ai.exceptions import AIError, OptionalDependencyError
    from dependencywitness.api.app import create_app
    from dependencywitness.api.security import (
        generate_session_token,
        validate_bind_host,
    )

    try:
        bind_host = validate_bind_host(host)
        token = generate_session_token()
        api = create_app(session_token=token, use_hash_fallback=use_hash_fallback)
        import uvicorn
    except OptionalDependencyError as exc:
        typer.echo(f"AI server unavailable: {exc}", err=True)
        raise typer.Exit(1) from exc
    except ImportError as exc:
        typer.echo("AI server unavailable: uvicorn is not installed. Run: uv sync --extra ai", err=True)
        raise typer.Exit(1) from exc
    except AIError as exc:
        typer.echo(f"AI server refused: {exc}", err=True)
        raise typer.Exit(1) from exc
    typer.echo(f"Starting loopback AI API at http://{bind_host}:{port}")
    typer.echo(f"Session token (memory-only, do not commit): {token}")
    uvicorn.run(api, host=bind_host, port=port, log_level="warning")


@ai_app.command("evaluate")
def ai_evaluate() -> None:
    """Run the deterministic built-in retrieval and temporal-leakage evaluation."""
    import tempfile

    from dependencywitness.ai.evaluation.metrics import EvalCase, run_retrieval_eval
    from dependencywitness.ai.indexing.index_manager import IndexManager
    from dependencywitness.ai.ingestion.documents import make_document
    from dependencywitness.ai.models.embeddings import LocalHashEmbeddings

    with tempfile.TemporaryDirectory(
        prefix="dw-ai-eval-", ignore_cleanup_errors=True
    ) as tmp:
        manager = IndexManager(Path(tmp) / "eval", LocalHashEmbeddings())
        docs = [
            make_document(
                document_id="doc-2022",
                content="Express 4 router documentation from 2022",
                source_type="documentation",
                investigation_id="eval",
                source_timestamp="2022-06-01T00:00:00Z",
            ),
            make_document(
                document_id="doc-2025",
                content="Express 5 router breaking change from 2025",
                source_type="documentation",
                investigation_id="eval",
                source_timestamp="2025-06-01T00:00:00Z",
            ),
        ]
        manager.index_documents("eval", "eval", [d for d in docs if d is not None])
        report = run_retrieval_eval(
            manager,
            "eval",
            [
                EvalCase(
                    case_id="historical-cutoff-2022",
                    query="Express router documentation",
                    expected_doc_ids=("doc-2022",),
                    forbidden_doc_ids=("doc-2025",),
                    cutoff_timestamp="2022-12-31T23:59:59Z",
                    top_k=5,
                ),
                EvalCase(
                    case_id="latest-breaking-change",
                    query="Express 5 breaking change",
                    expected_doc_ids=("doc-2025",),
                    top_k=5,
                ),
            ],
        )
    typer.echo(json.dumps(report, indent=2))


@app.command()
def investigate(
    repository: Path,
    package: str,
    output: Annotated[Path, typer.Option(help="New JSON output file.")],
    schema: Annotated[Path, typer.Option(help="Canonical investigation-v1.json schema.")],
    manifest: str = "package.json",
    limit: Annotated[int, typer.Option(min=1, max=30)] = 30,
) -> None:
    """Export historical declarations without executing repository code."""
    from jsonschema import ValidationError

    from dependencywitness.artifact import investigate as build
    from dependencywitness.contracts import (
        check_historical_references,
        validate_investigation,
    )
    from dependencywitness.history import HistoryError

    try:
        data = build(repository, package, manifest, limit)
        validate_investigation(data, json.loads(schema.read_text(encoding="utf-8")))
        errors = check_historical_references(data)
        if errors:
            raise HistoryError("Artifact contains invalid references.")
        encoded = json.dumps(data, ensure_ascii=True, indent=2).encode("utf-8")
        if len(encoded) > 2 * 1024 * 1024:
            raise HistoryError("Artifact exceeds browser import limit.")
        with output.open("xb") as stream:
            stream.write(encoded)
    except (HistoryError, OSError, ValueError, RecursionError, ValidationError) as exc:
        typer.echo(f"Investigation failed: {type(exc).__name__}", err=True)
        raise typer.Exit(1) from exc
    typer.echo("Investigation exported.")


@app.command()
def store(
    artifact: Path,
    database: Path,
    schema: Annotated[Path, typer.Option()],
) -> None:
    """Validate and persist a portable investigation in SQLite."""
    import sqlite3

    from jsonschema import ValidationError

    from dependencywitness.contracts import (
        check_historical_references,
        validate_investigation,
    )
    from dependencywitness.storage import MAX_ARTIFACT_BYTES, StorageError, save

    try:
        with artifact.open("rb") as stream:
            payload = stream.read(MAX_ARTIFACT_BYTES + 1)
        if len(payload) > MAX_ARTIFACT_BYTES:
            raise StorageError("Artifact too large.")
        data = json.loads(payload)
        validate_investigation(data, json.loads(schema.read_text(encoding="utf-8")))
        if check_historical_references(data):
            raise StorageError("Invalid artifact references.")
        save(database, data["id"], payload)
    except (OSError, ValueError, RecursionError, ValidationError, sqlite3.Error, StorageError) as exc:
        typer.echo(f"Storage failed: {type(exc).__name__}", err=True)
        raise typer.Exit(1) from exc
    typer.echo("Investigation stored.")


@app.command()
def restore(
    database: Path,
    identity: str,
    output: Annotated[Path, typer.Option()],
    schema: Annotated[Path, typer.Option()],
) -> None:
    """Restore and revalidate an investigation without overwriting files."""
    import sqlite3

    from jsonschema import ValidationError

    from dependencywitness.contracts import (
        check_historical_references,
        validate_investigation,
    )
    from dependencywitness.storage import StorageError, load

    try:
        payload = load(database, identity)
        data = json.loads(payload)
        validate_investigation(data, json.loads(schema.read_text(encoding="utf-8")))
        if check_historical_references(data):
            raise StorageError("Invalid artifact references.")
        with output.open("xb") as stream:
            stream.write(payload)
    except (OSError, ValueError, RecursionError, ValidationError, sqlite3.Error, StorageError) as exc:
        typer.echo(f"Restore failed: {type(exc).__name__}", err=True)
        raise typer.Exit(1) from exc
    typer.echo("Investigation restored.")
