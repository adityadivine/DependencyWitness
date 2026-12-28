"""Security helpers for the optional loopback-only local FastAPI service."""
from __future__ import annotations

import hmac
import json
import secrets
from typing import Any
from urllib.parse import urlparse

from dependencywitness.ai.config import ALLOWED_LOOPBACK_HOSTS, validate_loopback_url
from dependencywitness.ai.exceptions import AIError

MAX_API_REQUEST_BYTES = 2 * 1024 * 1024
DEFAULT_API_HOST = "127.0.0.1"
DEFAULT_API_PORT = 8765


def generate_session_token() -> str:
    return secrets.token_urlsafe(32)


def verify_bearer_token(authorization: str | None, expected_token: str) -> bool:
    if not authorization or not expected_token:
        return False
    parts = authorization.strip().split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return False
    return hmac.compare_digest(parts[1].strip(), expected_token)


def validate_bind_host(host: str) -> str:
    normalized = (host or "").strip().lower()
    if normalized not in ALLOWED_LOOPBACK_HOSTS:
        raise AIError("Local AI API must bind to a loopback address only.")
    return normalized


def validate_origin(origin: str | None, allowed_origins: set[str]) -> bool:
    """Allow requests with no Origin (CLI/curl) or explicitly allowlisted origins."""
    if not origin:
        return True
    cleaned = origin.strip().rstrip("/")
    if cleaned in allowed_origins:
        return True
    parsed = urlparse(cleaned)
    host = (parsed.hostname or "").lower()
    return parsed.scheme in ("http", "https") and host in ALLOWED_LOOPBACK_HOSTS


def validate_host_header(host_header: str | None) -> bool:
    """Reject non-loopback Host headers to mitigate DNS rebinding attacks."""
    if not host_header:
        return False
    raw = host_header.strip().lower()
    parsed = urlparse(f"http://{raw}")
    hostname = (parsed.hostname or "").lower()
    return hostname in ALLOWED_LOOPBACK_HOSTS


def check_request_size(content_length: int | None) -> None:
    if content_length is not None and content_length > MAX_API_REQUEST_BYTES:
        raise AIError("Request body exceeds the 2 MiB local API limit.")


def format_sse_event(event: str, payload: dict[str, Any]) -> str:
    """Serialize a structured Server-Sent Event frame."""
    safe_event = "".join(ch for ch in event if ch.isalnum() or ch in "_-") or "message"
    data = json.dumps(payload, ensure_ascii=True, separators=(",", ":"))
    return f"event: {safe_event}\ndata: {data}\n\n"


def api_base_url(host: str = DEFAULT_API_HOST, port: int = DEFAULT_API_PORT) -> str:
    bind = validate_bind_host(host)
    if not 1 <= port <= 65535:
        raise AIError("Local API port must be between 1 and 65535.")
    return validate_loopback_url(f"http://{bind}:{port}")
