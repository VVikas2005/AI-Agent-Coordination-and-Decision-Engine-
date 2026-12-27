import asyncio
import json
import os
import urllib.error
import urllib.request

from db.repository import tool_executions


class OllamaUnavailable(RuntimeError):
    pass


class OllamaHTTPError(RuntimeError):
    def __init__(self, status_code: int) -> None:
        super().__init__(f"Ollama returned HTTP {status_code}.")
        self.status_code = status_code


class OllamaResponseError(RuntimeError):
    pass


class OllamaOutputLimitError(OllamaResponseError):
    pass


class OllamaClient:
    def __init__(self) -> None:
        self.base_url = os.getenv(
            "OLLAMA_BASE_URL", "http://127.0.0.1:11434"
        ).rstrip("/")
        self.model = os.getenv("OLLAMA_MODEL", "qwen2.5:1.5b")
        try:
            configured_timeout = int(os.getenv("OLLAMA_TIMEOUT_SECONDS", "120"))
        except ValueError:
            configured_timeout = 120
        self.timeout_seconds = max(5, min(600, configured_timeout))

    async def chat(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        num_predict: int,
    ) -> str:
        try:
            return await asyncio.to_thread(
                self._tracked_chat,
                system_prompt,
                user_prompt,
                num_predict,
            )
        except OllamaOutputLimitError:
            return await asyncio.to_thread(
                self._tracked_chat,
                system_prompt,
                user_prompt,
                num_predict * 2,
            )

    def _tracked_chat(self, system_prompt: str, user_prompt: str, num_predict: int) -> str:
        inputs = {"model": self.model, "max_tokens": num_predict,
                  "system_prompt": system_prompt, "user_prompt": user_prompt}
        with tool_executions.call("language_model", "model", inputs) as record:
            record["output"] = self._chat_sync(system_prompt, user_prompt, num_predict)
        return record["output"]

    def _chat_sync(
        self,
        system_prompt: str,
        user_prompt: str,
        num_predict: int,
    ) -> str:
        request_body = json.dumps(
            {
                "model": self.model,
                "stream": False,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "options": {
                    "temperature": 0.2,
                    "num_predict": num_predict,
                },
            }
        ).encode("utf-8")
        request = urllib.request.Request(
            f"{self.base_url}/api/chat",
            data=request_body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        try:
            with urllib.request.urlopen(
                request, timeout=self.timeout_seconds
            ) as response:
                response_body = response.read()
        except urllib.error.HTTPError as error:
            raise OllamaHTTPError(error.code) from error
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            raise OllamaUnavailable(
                f"Could not connect to Ollama at {self.base_url}."
            ) from error

        try:
            payload = json.loads(response_body)
        except (json.JSONDecodeError, UnicodeDecodeError) as error:
            raise OllamaResponseError(
                "Ollama returned an invalid JSON response."
            ) from error

        if isinstance(payload, dict) and payload.get("done_reason") == "length":
            raise OllamaOutputLimitError(
                "Ollama reached its output limit before completing the response."
            )

        message = payload.get("message") if isinstance(payload, dict) else None
        content = message.get("content") if isinstance(message, dict) else None
        if not isinstance(content, str) or not content.strip():
            raise OllamaResponseError(
                "Ollama returned an empty or invalid message."
            )

        return content.strip()
