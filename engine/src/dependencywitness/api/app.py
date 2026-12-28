"""Optional loopback-only FastAPI application exposing local AI/RAG capabilities."""
from __future__ import annotations

import threading
from pathlib import Path
from typing import Any

from dependencywitness.ai.agents.graph import run_investigation
from dependencywitness.ai.chains.question_answering import build_rag_answer
from dependencywitness.ai.config import AIConfig
from dependencywitness.ai.exceptions import AIError, OptionalDependencyError
from dependencywitness.ai.indexing.index_manager import IndexManager
from dependencywitness.ai.ingestion.documents import ingest_investigation
from dependencywitness.ai.models.embeddings import (
    EmbeddingProvider,
    LocalHashEmbeddings,
    SentenceTransformerEmbeddings,
)
from dependencywitness.ai.models.ollama import OllamaProvider
from dependencywitness.ai.retrieval.filters import RetrievalFilter
from dependencywitness.ai.storage.checkpoints import CheckpointStore
from dependencywitness.ai.storage.conversations import ConversationStore
from dependencywitness.ai.storage.indexes import supports_fts5
from dependencywitness.api.security import (
    MAX_API_REQUEST_BYTES,
    check_request_size,
    format_sse_event,
    generate_session_token,
    validate_host_header,
    validate_origin,
    verify_bearer_token,
)


def create_app(
    config: AIConfig | None = None,
    *,
    session_token: str | None = None,
    allowed_origins: set[str] | None = None,
    use_hash_fallback: bool = False,
) -> Any:
    """Create the optional local FastAPI app (requires ``uv sync --extra ai``)."""
    try:
        import json as _json

        from fastapi import FastAPI, Header, HTTPException, Request
        from fastapi.middleware.cors import CORSMiddleware
        from fastapi.responses import StreamingResponse
    except ImportError as exc:
        raise OptionalDependencyError(
            "fastapi is not installed. Run: uv sync --extra ai"
        ) from exc

    cfg = config or AIConfig.from_env()
    token = session_token or generate_session_token()
    origins = allowed_origins or {
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "https://adityadivine.github.io",
    }
    embedder: EmbeddingProvider = (
        LocalHashEmbeddings()
        if use_hash_fallback
        else SentenceTransformerEmbeddings(
            cfg.embedding_model,
            allow_download=cfg.allow_model_download,
            batch_size=cfg.embedding_batch_size,
        )
    )
    index_dir = Path(cfg.index_dir)
    manager = IndexManager(index_dir, embedder)
    conversations = ConversationStore(index_dir / "metadata.sqlite")
    checkpoints = CheckpointStore(index_dir / "metadata.sqlite")
    provider = OllamaProvider(
        cfg.ollama_base_url,
        timeout_seconds=cfg.request_timeout_seconds,
        max_response_bytes=cfg.max_response_bytes,
    )
    cancel_events: dict[str, threading.Event] = {}

    app = FastAPI(title="DependencyWitness Local AI API", version="1.0.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=sorted(origins),
        allow_credentials=False,
        allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )

    def require_auth(
        request: Request, authorization: str | None = Header(default=None)
    ) -> None:
        if not validate_host_header(request.headers.get("host")):
            raise HTTPException(status_code=403, detail="Host header not permitted.")
        if not validate_origin(request.headers.get("origin"), origins):
            raise HTTPException(status_code=403, detail="Origin not permitted.")
        if not verify_bearer_token(authorization, token):
            raise HTTPException(status_code=401, detail="Invalid session token.")
        cl = request.headers.get("content-length")
        if cl and cl.isdigit():
            try:
                check_request_size(int(cl))
            except AIError as exc:
                raise HTTPException(status_code=413, detail=str(exc)) from exc

    async def read_bounded_json(request: Request) -> dict[str, Any]:
        raw = await request.body()
        if len(raw) > MAX_API_REQUEST_BYTES:
            raise HTTPException(
                status_code=413, detail="Request body exceeds the 2 MiB local API limit."
            )
        try:
            body = _json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, ValueError, RecursionError) as exc:
            raise HTTPException(status_code=400, detail="Invalid JSON request body.") from exc
        if not isinstance(body, dict):
            raise HTTPException(status_code=400, detail="JSON object body required.")
        return body

    @app.get("/api/v1/health")
    def health() -> dict[str, Any]:
        return {
            "status": "ok",
            "ollama_available": provider.is_available(),
            "fts5_available": supports_fts5(),
        }

    @app.get("/api/v1/capabilities")
    def capabilities(request: Request, authorization: str | None = Header(default=None)) -> dict[str, Any]:
        require_auth(request, authorization)
        return {
            "embedding_model": embedder.model_name,
            "allow_model_download": cfg.allow_model_download,
            "telemetry_enabled": False,
            "fts5_available": supports_fts5(),
            "ollama_available": provider.is_available(),
        }

    @app.get("/api/v1/models")
    def list_models(request: Request, authorization: str | None = Header(default=None)) -> dict[str, Any]:
        require_auth(request, authorization)
        models = provider.list_models()
        return {"models": [m.__dict__ for m in models]}

    @app.get("/api/v1/indexes")
    def list_indexes(request: Request, authorization: str | None = Header(default=None)) -> dict[str, Any]:
        require_auth(request, authorization)
        return {"indexes": [rec.__dict__ for rec in manager.metadata.list_indexes()]}

    @app.post("/api/v1/indexes")
    async def create_index(request: Request, authorization: str | None = Header(default=None)) -> dict[str, Any]:
        require_auth(request, authorization)
        body = await read_bounded_json(request)
        artifact = body.get("artifact")
        if not isinstance(artifact, dict) or "id" not in artifact:
            raise HTTPException(status_code=400, detail="Valid investigation artifact required.")
        index_id = str(body.get("index_id") or artifact["id"])
        docs = ingest_investigation(artifact)
        summary = manager.index_documents(
            index_id, str(artifact["id"]), docs, max_chunks=cfg.max_indexed_chunks
        )
        return summary.__dict__

    @app.delete("/api/v1/indexes/{index_id}")
    def delete_index(
        index_id: str, request: Request, authorization: str | None = Header(default=None)
    ) -> dict[str, Any]:
        require_auth(request, authorization)
        return {"deleted": manager.delete_index(index_id)}

    @app.post("/api/v1/search")
    async def search(request: Request, authorization: str | None = Header(default=None)) -> dict[str, Any]:
        require_auth(request, authorization)
        body = await read_bounded_json(request)
        index_id = str(body.get("index_id") or "")
        query = str(body.get("query") or "")
        cutoff = body.get("cutoff_timestamp")
        top_k = int(body.get("top_k") or cfg.retrieved_chunks)
        hits = manager.search(
            index_id,
            query,
            top_k=min(max(1, top_k), 50),
            max_candidates=cfg.max_candidates,
            retrieval_filter=RetrievalFilter(cutoff_timestamp=cutoff) if cutoff else None,
        )
        return {
            "hits": [
                {
                    "chunk_id": h.chunk_id,
                    "score": h.score,
                    "content": h.content,
                    "metadata": h.metadata,
                    "sources": list(h.sources),
                }
                for h in hits
            ]
        }

    @app.post("/api/v1/chat")
    async def chat(request: Request, authorization: str | None = Header(default=None)) -> dict[str, Any]:
        require_auth(request, authorization)
        body = await read_bounded_json(request)
        index_id = str(body.get("index_id") or "")
        question = str(body.get("question") or "")
        model = str(body.get("model") or cfg.chat_model or "")
        if not model:
            raise HTTPException(status_code=400, detail="Model name is required.")
        cutoff = body.get("cutoff_timestamp")
        hits = manager.search(
            index_id,
            question,
            top_k=cfg.retrieved_chunks,
            max_candidates=cfg.max_candidates,
            retrieval_filter=RetrievalFilter(cutoff_timestamp=cutoff) if cutoff else None,
        )
        answer = build_rag_answer(question, hits, provider, model)
        cid = body.get("conversation_id")
        if not cid or conversations.get_conversation(str(cid)) is None:
            cid = conversations.create_conversation(index_id, question).conversation_id
        conversations.append_message(str(cid), "user", question)
        conversations.append_message(
            str(cid),
            "assistant",
            answer.answer,
            citations=[c.to_dict() for c in answer.citations],
        )
        return {"conversation_id": str(cid), **answer.to_dict()}

    @app.post("/api/v1/investigations")
    async def start_investigation(
        request: Request, authorization: str | None = Header(default=None)
    ) -> dict[str, Any]:
        require_auth(request, authorization)
        body = await read_bounded_json(request)
        model = str(body.get("model") or cfg.chat_model or "")
        if not model:
            raise HTTPException(status_code=400, detail="Model name is required.")
        event = threading.Event()
        state = run_investigation(
            question=str(body.get("question") or ""),
            index_id=str(body.get("index_id") or ""),
            manager=manager,
            provider=provider,
            model=model,
            checkpoint_store=checkpoints,
            cutoff_timestamp=body.get("cutoff_timestamp"),
            require_approval=bool(body.get("require_approval", False)),
            cancel_event=event,
        )
        cancel_events[state.investigation_id] = event
        return state.to_dict()

    @app.post("/api/v1/investigations/stream")
    async def stream_investigation(
        request: Request, authorization: str | None = Header(default=None)
    ) -> Any:
        import asyncio

        require_auth(request, authorization)
        body = await read_bounded_json(request)
        model = str(body.get("model") or cfg.chat_model or "")
        if not model:
            raise HTTPException(status_code=400, detail="Model name is required.")

        loop = asyncio.get_running_loop()
        event_queue: asyncio.Queue[str | None] = asyncio.Queue(maxsize=256)
        cancel_event = threading.Event()
        question = str(body.get("question") or "")
        index_id = str(body.get("index_id") or "")
        cutoff = body.get("cutoff_timestamp")
        require_approval = bool(body.get("require_approval", False))

        def push_frame(frame: str | None) -> None:
            def _put() -> None:
                if event_queue.full():
                    if frame is not None:
                        return
                    try:
                        event_queue.get_nowait()
                    except asyncio.QueueEmpty:
                        pass
                event_queue.put_nowait(frame)

            try:
                loop.call_soon_threadsafe(_put)
            except RuntimeError:
                # Event loop already closed (client disconnected).
                pass

        def emit(name: str, payload: dict[str, Any]) -> None:
            if name == "investigation_started" and "investigation_id" in payload:
                cancel_events[str(payload["investigation_id"])] = cancel_event
            push_frame(format_sse_event(name, payload))

        def worker() -> None:
            try:
                state = run_investigation(
                    question=question,
                    index_id=index_id,
                    manager=manager,
                    provider=provider,
                    model=model,
                    checkpoint_store=checkpoints,
                    cutoff_timestamp=cutoff,
                    require_approval=require_approval,
                    cancel_event=cancel_event,
                    on_event=emit,
                )
                cancel_events[state.investigation_id] = cancel_event
                push_frame(format_sse_event("result", state.to_dict()))
            except Exception as exc:  # noqa: BLE001 - emit safe failure frame
                push_frame(format_sse_event("investigation_failed", {"error": type(exc).__name__}))
            finally:
                push_frame(None)

        thread = threading.Thread(target=worker, daemon=True)
        thread.start()

        async def iter_frames():
            try:
                while True:
                    frame = await event_queue.get()
                    if frame is None:
                        break
                    yield frame
            finally:
                cancel_event.set()

        return StreamingResponse(iter_frames(), media_type="text/event-stream")

    @app.get("/api/v1/investigations/{investigation_id}")
    def get_investigation(
        investigation_id: str,
        request: Request,
        authorization: str | None = Header(default=None),
    ) -> dict[str, Any]:
        require_auth(request, authorization)
        state = checkpoints.load(investigation_id)
        if state is None:
            raise HTTPException(status_code=404, detail="Investigation not found.")
        return state.to_dict()

    @app.post("/api/v1/investigations/{investigation_id}/approve")
    async def approve_investigation(
        investigation_id: str,
        request: Request,
        authorization: str | None = Header(default=None),
    ) -> dict[str, Any]:
        require_auth(request, authorization)
        state = checkpoints.load(investigation_id)
        if state is None:
            raise HTTPException(status_code=404, detail="Investigation not found.")
        body = await request.json()
        model = str(body.get("model") or cfg.chat_model or "")
        if not model:
            raise HTTPException(status_code=400, detail="Model name is required.")
        resumed = run_investigation(
            question=state.question,
            index_id=state.index_id,
            manager=manager,
            provider=provider,
            model=model,
            checkpoint_store=checkpoints,
            state=state,
            require_approval=True,
            approved=True,
        )
        return resumed.to_dict()

    @app.post("/api/v1/investigations/{investigation_id}/cancel")
    def cancel_investigation(
        investigation_id: str,
        request: Request,
        authorization: str | None = Header(default=None),
    ) -> dict[str, Any]:
        require_auth(request, authorization)
        event = cancel_events.get(investigation_id)
        if event is not None:
            event.set()
        state = checkpoints.load(investigation_id)
        if state is None:
            raise HTTPException(status_code=404, detail="Investigation not found.")
        state.status = "cancelled"
        checkpoints.save(state)
        return state.to_dict()

    @app.get("/api/v1/conversations")
    def list_conversations(
        request: Request, authorization: str | None = Header(default=None)
    ) -> dict[str, Any]:
        require_auth(request, authorization)
        return {"conversations": [c.__dict__ for c in conversations.list_conversations()]}

    @app.get("/api/v1/conversations/{conversation_id}")
    def get_conversation(
        conversation_id: str,
        request: Request,
        authorization: str | None = Header(default=None),
    ) -> dict[str, Any]:
        require_auth(request, authorization)
        loaded = conversations.get_conversation(conversation_id)
        if loaded is None:
            raise HTTPException(status_code=404, detail="Conversation not found.")
        rec, msgs = loaded
        return {
            "conversation": rec.__dict__,
            "messages": [m.__dict__ for m in msgs],
        }

    @app.delete("/api/v1/conversations/{conversation_id}")
    def delete_conversation(
        conversation_id: str,
        request: Request,
        authorization: str | None = Header(default=None),
    ) -> dict[str, Any]:
        require_auth(request, authorization)
        return {"deleted": conversations.delete_conversation(conversation_id)}

    return app
