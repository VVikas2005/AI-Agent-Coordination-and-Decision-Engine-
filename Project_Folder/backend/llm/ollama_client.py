import os
import asyncio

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
        self.base_url = os.getenv(
            "OLLAMA_BASE_URL", "http://127.0.0.1:11434"
        ).rstrip("/")
        self.model = os.getenv("OLLAMA_MODEL", "qwen2.5:1.5b")
        self.role_models = {
            "planning": os.getenv("PLANNING_MODEL", os.getenv("OLLAMA_MODEL", "qwen3:8b")),
            "research": os.getenv("RESEARCH_MODEL", os.getenv("OLLAMA_MODEL", "qwen3:8b")),
            "analysis": os.getenv("ANALYSIS_MODEL", os.getenv("OLLAMA_MODEL", "qwen3:8b")),
            "decision": os.getenv("DECISION_MODEL", os.getenv("OLLAMA_MODEL", "qwen3:8b")),
            "response": os.getenv("RESPONSE_MODEL", os.getenv("OLLAMA_MODEL", "qwen3:8b")),
        }
        try:
            self.temperature = max(
                0.0,
                min(1.0, float(os.getenv("OLLAMA_TEMPERATURE", "0.2"))),
            )
        except ValueError:
            self.temperature = 0.2
        self.used_models: dict[str, str] = {}
        self._model_cache: dict[str, ChatOllama] = {}
        try:
            configured_timeout = int(os.getenv("OLLAMA_TIMEOUT_SECONDS", "300"))
        except ValueError:
            configured_timeout = 300
        self.timeout_seconds = max(5, min(600, configured_timeout))
        self._model = self._get_model(self.model)

    def model_for_role(self, role_id: str) -> str:
        return self.role_models.get(role_id, self.model)

    def _get_model(self, model_name: str) -> ChatOllama:
        cached = self._model_cache.get(model_name)
        if cached is not None:
            return cached
        model = ChatOllama(
            model=model_name,
            base_url=self.base_url,
            async_client_kwargs={"timeout": self.timeout_seconds},
        )
        self._model_cache[model_name] = model
        return model

    def model_for_prompt(self, system_prompt: str) -> tuple[str, str]:
        for role_id, name in (
            ("planning", "Planning Agent"),
            ("research", "Research Agent"),
            ("analysis", "Analysis Agent"),
            ("decision", "Decision Agent"),
            ("response", "Response Generation Agent"),
        ):
            if name in system_prompt:
                return role_id, self.model_for_role(role_id)
        return "default", self.model

    async def chat(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        num_predict: int,
    ) -> str:
        role_id, selected_model = self.model_for_prompt(system_prompt)
        fallback_model = os.getenv(
            "OLLAMA_FALLBACK_MODEL",
            "qwen2.5:1.5b",
        ).strip()
        candidate_models = [selected_model]
        if fallback_model and fallback_model != selected_model:
            candidate_models.append(fallback_model)

        role_temperature = (
            0.1
            if role_id in {"planning", "research", "analysis", "decision"}
            else self.temperature
        )
        last_unavailable: OllamaUnavailable | None = None
        for candidate_index, candidate_model in enumerate(candidate_models):
            model = self._get_model(candidate_model)
            for attempt in range(2):
                try:
                    response = await self._chat_once(
                        system_prompt=system_prompt,
                        user_prompt=user_prompt,
                        num_predict=num_predict,
                        model=model,
                        model_name=candidate_model,
                        temperature=role_temperature,
                    )
                    self.used_models[role_id] = candidate_model
                    return response
                except OllamaOutputLimitError:
                    if attempt == 0:
                        num_predict *= 2
                        continue
                    raise
                except OllamaHTTPError as error:
                    if attempt == 0 and error.status_code in {429, 502, 503, 504}:
                        await asyncio.sleep(0.5)
                        continue
                    raise
                except OllamaUnavailable as error:
                    last_unavailable = error
                    if candidate_index < len(candidate_models) - 1:
                        break
                    if attempt == 0:
                        await asyncio.sleep(1.0)
                        continue
                    raise
        if last_unavailable is not None:
            raise last_unavailable

    async def _chat_once(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        num_predict: int,
        model: ChatOllama | None = None,
        model_name: str | None = None,
        temperature: float | None = None,
    ) -> str:
        try:
            selected_model = model or self._model
            response = await selected_model.ainvoke(
                [
                    ("system", system_prompt),
                    ("human", user_prompt),
                ],
                options={
                    "temperature": (
                        temperature
                        if temperature is not None
                        else self.temperature
                    ),
                    "num_predict": num_predict,
                },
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
