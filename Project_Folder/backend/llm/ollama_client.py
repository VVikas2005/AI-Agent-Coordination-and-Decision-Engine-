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
    def __init__(self, model: str | None = None) -> None:
        self.base_url = os.getenv(
            "OLLAMA_BASE_URL", "http://127.0.0.1:11434"
        ).rstrip("/")
        self.model = model or os.getenv("OLLAMA_MODEL", "qwen2.5:1.5b")
        try:
            configured_timeout = int(os.getenv("OLLAMA_TIMEOUT_SECONDS", "120"))
        except ValueError:
            configured_timeout = 120
        self.timeout_seconds = max(5, min(600, configured_timeout))
        self._model = ChatOllama(
            model=self.model,
            base_url=self.base_url,
            async_client_kwargs={"timeout": self.timeout_seconds},
        )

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
        try:
            response = await self._model.ainvoke(
                [
                    ("system", system_prompt),
                    ("human", user_prompt),
                ],
                options={"temperature": 0.2, "num_predict": num_predict},
                stream=False,
            )
        except ResponseError as error:
            raise OllamaHTTPError(error.status_code) from error
        except (httpx.HTTPError, TimeoutError, OSError) as error:
            raise OllamaUnavailable(
                f"Could not connect to Ollama at {self.base_url}."
            ) from error

        metadata = getattr(response, "response_metadata", None)
        if isinstance(metadata, dict) and metadata.get("done_reason") == "length":
            raise OllamaOutputLimitError(
                "Ollama reached its output limit before completing the response."
            )

        content = getattr(response, "content", None)
        if not isinstance(content, str) or not content.strip():
            raise OllamaResponseError(
                "Ollama returned an empty or invalid message."
            )
        return content.strip()
