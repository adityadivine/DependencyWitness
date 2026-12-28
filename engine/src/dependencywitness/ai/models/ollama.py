"""Local Ollama HTTP adapter (loopback-only, stdlib-only, no cloud fallback)."""
from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any

from dependencywitness.ai.config import DEFAULT_OLLAMA_URL, validate_loopback_url
from dependencywitness.ai.exceptions import ProviderUnavailableError
from dependencywitness.ai.models.provider import (
    GenerationRequest,
    GenerationResponse,
    ModelInfo,
)


class OllamaProvider:
    """Minimal, bounded HTTP client for a locally running Ollama server."""

    name = "ollama"

    def __init__(
        self,
        base_url: str = DEFAULT_OLLAMA_URL,
        *,
        timeout_seconds: int = 30,
        max_response_bytes: int = 4 * 1024 * 1024,
    ) -> None:
        self.base_url = validate_loopback_url(base_url)
        self.timeout_seconds = timeout_seconds
        self.max_response_bytes = max_response_bytes

    def _request_json(
        self, path: str, payload: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        url = f"{self.base_url}{path}"
        data = (
            json.dumps(payload, ensure_ascii=True).encode("utf-8")
            if payload is not None
            else None
        )
        headers = {"Accept": "application/json"}
        if data is not None:
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(
            url,
            data=data,
            headers=headers,
            method="POST" if data is not None else "GET",
        )
        try:
            with urllib.request.urlopen(
                req, timeout=self.timeout_seconds
            ) as response:
                raw = response.read(self.max_response_bytes + 1)
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise ProviderUnavailableError(
                "Local Ollama server is unavailable at the configured loopback URL."
            ) from exc
        if len(raw) > self.max_response_bytes:
            raise ProviderUnavailableError(
                "Local Ollama response exceeded the configured size limit."
            )
        try:
            parsed = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, ValueError, RecursionError) as exc:
            raise ProviderUnavailableError(
                "Local Ollama returned malformed JSON."
            ) from exc
        if not isinstance(parsed, dict):
            raise ProviderUnavailableError(
                "Local Ollama returned an unexpected JSON shape."
            )
        return parsed

    def is_available(self) -> bool:
        try:
            self._request_json("/api/version")
        except ProviderUnavailableError:
            return False
        return True

    def list_models(self) -> list[ModelInfo]:
        data = self._request_json("/api/tags")
        raw_models = data.get("models")
        if not isinstance(raw_models, list):
            return []
        models: list[ModelInfo] = []
        for entry in raw_models:
            if not isinstance(entry, dict):
                continue
            name = entry.get("name")
            if not isinstance(name, str) or not name.strip():
                continue
            details = entry.get("details")
            details_dict = details if isinstance(details, dict) else {}
            size = entry.get("size")
            models.append(
                ModelInfo(
                    name=name.strip(),
                    size_bytes=size if isinstance(size, int) and not isinstance(size, bool) else None,
                    digest=entry.get("digest") if isinstance(entry.get("digest"), str) else None,
                    modified_at=(
                        entry.get("modified_at")
                        if isinstance(entry.get("modified_at"), str)
                        else None
                    ),
                    family=(
                        details_dict.get("family")
                        if isinstance(details_dict.get("family"), str)
                        else None
                    ),
                    parameter_size=(
                        details_dict.get("parameter_size")
                        if isinstance(details_dict.get("parameter_size"), str)
                        else None
                    ),
                    quantization_level=(
                        details_dict.get("quantization_level")
                        if isinstance(details_dict.get("quantization_level"), str)
                        else None
                    ),
                )
            )
        return sorted(models, key=lambda item: item.name)

    def generate(self, request: GenerationRequest) -> GenerationResponse:
        if not request.model.strip():
            raise ProviderUnavailableError("A local Ollama model name must be selected.")
        payload: dict[str, Any] = {
            "model": request.model,
            "prompt": request.prompt,
            "stream": False,
            "options": {
                "temperature": request.temperature,
                "num_predict": request.max_tokens,
            },
        }
        if request.system:
            payload["system"] = request.system
        data = self._request_json("/api/generate", payload)
        text = data.get("response")
        if not isinstance(text, str):
            raise ProviderUnavailableError(
                "Local Ollama generation response is missing text."
            )
        prompt_count = data.get("prompt_eval_count")
        eval_count = data.get("eval_count")
        return GenerationResponse(
            model=request.model,
            text=text,
            done_reason=(
                data.get("done_reason")
                if isinstance(data.get("done_reason"), str)
                else None
            ),
            prompt_eval_count=(
                prompt_count
                if isinstance(prompt_count, int) and not isinstance(prompt_count, bool)
                else None
            ),
            eval_count=(
                eval_count
                if isinstance(eval_count, int) and not isinstance(eval_count, bool)
                else None
            ),
        )
