import sys

import pytest
from typer.testing import CliRunner

from dependencywitness.ai.exceptions import AIError, OptionalDependencyError
from dependencywitness.api.app import create_app
from dependencywitness.api.security import (
    MAX_API_REQUEST_BYTES,
    api_base_url,
    check_request_size,
    format_sse_event,
    generate_session_token,
    validate_bind_host,
    validate_host_header,
    validate_origin,
    verify_bearer_token,
)
from dependencywitness.cli import app


def test_loopback_bind_host_and_bearer_auth():
    assert validate_bind_host("127.0.0.1") == "127.0.0.1"
    assert validate_bind_host("localhost") == "localhost"
    with pytest.raises(AIError, match="loopback"):
        validate_bind_host("0.0.0.0")
    assert api_base_url("127.0.0.1", 8765) == "http://127.0.0.1:8765"

    token = generate_session_token()
    assert len(token) >= 32
    assert verify_bearer_token(f"Bearer {token}", token) is True
    assert verify_bearer_token("Bearer wrong", token) is False
    assert verify_bearer_token(None, token) is False


def test_origin_validation_request_size_and_sse():
    allowed = {"https://adityadivine.github.io"}
    assert validate_origin(None, allowed) is True
    assert validate_origin("https://adityadivine.github.io", allowed) is True
    assert validate_origin("http://localhost:5173", allowed) is True
    assert validate_origin("https://evil.example", allowed) is False

    check_request_size(1024)
    with pytest.raises(AIError, match="2 MiB"):
        check_request_size(MAX_API_REQUEST_BYTES + 1)

    frame = format_sse_event("tool_completed!", {"step": "search", "hits": 3})
    assert frame.startswith("event: tool_completed\n")
    assert 'data: {"step":"search","hits":3}\n\n' in frame


def test_create_app_fails_cleanly_without_fastapi(monkeypatch):
    monkeypatch.setitem(sys.modules, "fastapi", None)
    with pytest.raises(OptionalDependencyError, match="uv sync --extra ai"):
        create_app()


def test_cli_ai_serve_refuses_non_loopback_host():
    res = CliRunner().invoke(app, ["ai", "serve", "--host", "0.0.0.0"])
    assert res.exit_code == 1
    assert "loopback" in res.output.lower()


def test_host_header_blocks_dns_rebinding():
    assert validate_host_header("127.0.0.1:8765") is True
    assert validate_host_header("localhost:8765") is True
    assert validate_host_header("[::1]:8765") is True
    assert validate_host_header("evil.example:8765") is False
    assert validate_host_header(None) is False
