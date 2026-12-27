import os

import httpx
from langchain_ollama import ChatOllama
from ollama import ResponseError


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
        configured_url = (os.getenv("OLLAMA_BASE_URL") or "").strip()
        self.configured_base_url = bool(configured_url)
        self.base_url = (configured_url or "http://127.0.0.1:11434").rstrip("/")
        self.model = (os.getenv("OLLAMA_MODEL") or "qwen2.5:1.5b").strip()
        self.api_key = (os.getenv("OLLAMA_API_KEY") or "").strip()
        try:
            configured_timeout = int(os.getenv("OLLAMA_TIMEOUT_SECONDS", "300"))
        except ValueError:
            configured_timeout = 300
        self.timeout_seconds = max(5, min(600, configured_timeout))
        async_client_kwargs: dict = {"timeout": self.timeout_seconds}
        if self.api_key:
            async_client_kwargs["headers"] = {
                "Authorization": f"Bearer {self.api_key}"
            }
        self._model = ChatOllama(
            model=self.model,
            base_url=self.base_url,
            async_client_kwargs=async_client_kwargs,
        )

    def uses_localhost(self) -> bool:
        from db.mongo import is_localhost_url

        return is_localhost_url(self.base_url)

    def configuration_issue(self) -> str | None:
        from db.mongo import is_production

        if is_production() and (not self.configured_base_url or self.uses_localhost()):
            return (
                "OLLAMA_BASE_URL is not configured for a cloud-reachable Ollama endpoint. "
                "Local Ollama (127.0.0.1:11434) is not accessible from Render."
            )
        return None

    def public_status(self) -> dict[str, object]:
        issue = self.configuration_issue()
        return {
            "provider": "ollama",
            "configured": issue is None,
            "model": self.model,
            "uses_localhost": self.uses_localhost(),
            "auth_header_configured": bool(self.api_key),
        }

    async def chat(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        num_predict: int,
    ) -> str:
        try:
            return await self._chat_once(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                num_predict=num_predict,
            )
        except OllamaOutputLimitError:
            return await self._chat_once(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                num_predict=num_predict * 2,
            )

    async def _chat_once(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        num_predict: int,
    ) -> str:
        issue = self.configuration_issue()
        if issue is not None:
            raise OllamaUnavailable(issue)
        try:
            # Stream so long generations keep the HTTP connection alive (important
            # when Ollama is reached through proxies/tunnels with idle timeouts).
            chunks = []
            async for chunk in self._model.astream(
                [
                    ("system", system_prompt),
                    ("human", user_prompt),
                ],
                options={"temperature": 0.2, "num_predict": num_predict},
            ):
                chunks.append(chunk)
        except ResponseError as error:
            raise OllamaHTTPError(error.status_code) from error
        except (httpx.HTTPError, TimeoutError, OSError) as error:
            raise OllamaUnavailable(
                f"Could not connect to Ollama at {self.base_url}."
            ) from error

        response = chunks[-1] if chunks else None
        metadata = getattr(response, "response_metadata", None) if response else None
        if isinstance(metadata, dict) and metadata.get("done_reason") == "length":
            raise OllamaOutputLimitError(
                "Ollama reached its output limit before completing the response."
            )

        content_parts = []
        for chunk in chunks:
            part = getattr(chunk, "content", None)
            if isinstance(part, str):
                content_parts.append(part)
        content = "".join(content_parts).strip()
        if not content:
            raise OllamaResponseError(
                "Ollama returned an empty or invalid message."
            )
        return content
