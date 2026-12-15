"""Small asynchronous Ollama chat client using the Python standard library."""
from __future__ import annotations

import asyncio
import json
import os
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


class OllamaUnavailable(RuntimeError):
    """Ollama could not be reached."""


class OllamaHTTPError(RuntimeError):
    """Ollama returned a non-success HTTP response."""

    def __init__(self, status_code: int, detail: str) -> None:
        self.status_code = status_code
        super().__init__(detail)


class OllamaResponseError(RuntimeError):
    """Ollama returned a malformed or unsuccessful response."""


class OllamaOutputLimitError(RuntimeError):
    """The model exhausted its output limit on every attempt."""


class OllamaClient:
    def __init__(self) -> None:
        self.base_url = os.getenv(
            "OLLAMA_BASE_URL", "http://127.0.0.1:11434"
        ).rstrip("/")
        self.model = os.getenv("OLLAMA_MODEL", "qwen2.5:1.5b")
        self.timeout = float(os.getenv("OLLAMA_TIMEOUT_SECONDS", "120"))
        if self.timeout <= 0:
            raise ValueError("OLLAMA_TIMEOUT_SECONDS must be greater than zero.")

    async def chat(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        num_predict: int,
    ) -> str:
        return await asyncio.to_thread(
            self._chat_sync, system_prompt, user_prompt, num_predict
        )

    def _chat_sync(
        self, system_prompt: str, user_prompt: str, num_predict: int
    ) -> str:
        requested_tokens = num_predict
        for attempt in range(2):
            payload = self._request(
                {
                    "model": self.model,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                    "stream": False,
                    "options": {"num_predict": requested_tokens},
                }
            )
            if payload.get("done_reason") == "length":
                if attempt == 0:
                    requested_tokens *= 2
                    continue
                raise OllamaOutputLimitError("Ollama output limit reached.")

            message = payload.get("message")
            content = message.get("content") if isinstance(message, dict) else None
            if not isinstance(content, str) or not content.strip():
                detail = payload.get("error") or "Ollama returned no message content."
                raise OllamaResponseError(str(detail))
            return content.strip()

        raise OllamaOutputLimitError("Ollama output limit reached.")

    def _request(self, payload: dict[str, Any]) -> dict[str, Any]:
        request = Request(
            f"{self.base_url}/api/chat",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urlopen(request, timeout=self.timeout) as response:
                body = response.read()
        except HTTPError as error:
            detail = error.read().decode("utf-8", errors="replace")
            raise OllamaHTTPError(
                error.code, detail or str(error.reason)
            ) from error
        except (URLError, TimeoutError, OSError) as error:
            raise OllamaUnavailable(
                f"Cannot connect to Ollama at {self.base_url}: {error}"
            ) from error

        try:
            result = json.loads(body)
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise OllamaResponseError("Ollama returned invalid JSON.") from error
        if not isinstance(result, dict):
            raise OllamaResponseError("Ollama returned an unexpected response.")
        if result.get("error"):
            raise OllamaResponseError(str(result["error"]))
        return result
