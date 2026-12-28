import os
import json
import asyncio

import httpx
from langchain_ollama import ChatOllama
from ollama import ResponseError

from backend.workflow.json_utils import close_truncated_json_object, extract_json_object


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


# Local Ollama often serves a single model slot (-np 1). When concurrent requests
# queue inside Ollama behind a proxy/tunnel with a fixed read timeout (e.g. 120s),
# each queued call can exceed that timeout. Serializing generations in-process
# avoids building that hidden queue and keeps each HTTP call within the limit.
_generation_lock = asyncio.Lock()


class OllamaClient:
    def __init__(self) -> None:
        configured_url = (os.getenv("OLLAMA_BASE_URL") or "").strip()
        self.configured_base_url = bool(configured_url)
        self.base_url = (configured_url or "http://127.0.0.1:11434").rstrip("/")
        self.model = (os.getenv("OLLAMA_MODEL") or "qwen2.5:1.5b").strip()
        self.role_models = {
            "planning": os.getenv("PLANNING_MODEL", os.getenv("OLLAMA_MODEL", self.model)).strip(),
            "research": os.getenv("RESEARCH_MODEL", os.getenv("OLLAMA_MODEL", self.model)).strip(),
            "analysis": os.getenv("ANALYSIS_MODEL", os.getenv("OLLAMA_MODEL", self.model)).strip(),
            "decision": os.getenv("DECISION_MODEL", os.getenv("OLLAMA_MODEL", self.model)).strip(),
            "response": os.getenv("RESPONSE_MODEL", os.getenv("OLLAMA_MODEL", self.model)).strip(),
        }
        self.used_models: dict[str, str] = {}
        self._model_cache: dict[str, ChatOllama] = {}
        try:
            self.temperature = max(
                0.0,
                min(1.0, float(os.getenv("OLLAMA_TEMPERATURE", "0.2"))),
            )
        except ValueError:
            self.temperature = 0.2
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
        self._model = self._get_model(self.model)

    def model_for_role(self, role_id: str) -> str:
        return self.role_models.get(role_id, self.model)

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

    def _get_model(self, model_name: str) -> ChatOllama:
        cached = self._model_cache.get(model_name)
        if cached is not None:
            return cached
        async_client_kwargs: dict = {"timeout": self.timeout_seconds}
        if self.api_key:
            async_client_kwargs["headers"] = {
                "Authorization": f"Bearer {self.api_key}"
            }
        model = ChatOllama(
            model=model_name,
            base_url=self.base_url,
            async_client_kwargs=async_client_kwargs,
        )
        self._model_cache[model_name] = model
        return model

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
        role_id, selected_model = self.model_for_prompt(system_prompt)
        fallback_model = (os.getenv("OLLAMA_FALLBACK_MODEL") or "qwen2.5:1.5b").strip()
        candidate_models = [selected_model]
        if fallback_model and fallback_model != selected_model:
            candidate_models.append(fallback_model)
        temperature = 0.1 if role_id in {"planning", "research", "analysis", "decision"} else self.temperature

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
                        temperature=temperature,
                    )
                    self.used_models[role_id] = candidate_model
                    return response
                except OllamaOutputLimitError:
                    if attempt == 0:
                        # Bounded bump only: doubling num_predict created
                        # 1300-1800 token generations (>2-3 min on local CPU).
                        num_predict = min(num_predict + 100, 1600)
                        user_prompt = (
                            user_prompt
                            + "\n\nPREVIOUS REPLY WAS CUT OFF. Return ONLY compact valid JSON: "
                            "short phrases (max 8 words per string), 1-2 items per list, "
                            "and close every bracket. No markdown or extra prose."
                        )
                        continue
                    raise
                except OllamaHTTPError as error:
                    if attempt == 0 and error.status_code in {429, 502, 503, 504, 524}:
                        await asyncio.sleep(0.5)
                        continue
                    if candidate_index < len(candidate_models) - 1:
                        break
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
        issue = self.configuration_issue()
        if issue is not None:
            raise OllamaUnavailable(issue)
        try:
            # Stream so long generations keep the HTTP connection alive (important
            # when Ollama is reached through proxies/tunnels with idle timeouts),
            # and serialize generations so requests do not pile up in Ollama's queue.
            chunks = []
            selected_model = model or self._model
            async with _generation_lock:
                async for chunk in selected_model.astream(
                    [
                        ("system", system_prompt),
                        ("human", user_prompt),
                    ],
                    options={
                        "temperature": temperature if temperature is not None else self.temperature,
                        "num_predict": num_predict,
                    },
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

        content_parts = []
        for chunk in chunks:
            part = getattr(chunk, "content", None)
            if isinstance(part, str):
                content_parts.append(part)
        content = "".join(content_parts).strip()

        if isinstance(metadata, dict) and metadata.get("done_reason") == "length":
            # Small models often emit a complete JSON object and then keep adding
            # prose until num_predict, or lose only the final closing brackets.
            # Reuse/salvage that JSON locally instead of regenerating on CPU.
            parsed = extract_json_object(content) or close_truncated_json_object(content)
            if parsed is None:
                raise OllamaOutputLimitError(
                    "Ollama reached its output limit before completing the response."
                )
            return json.dumps(parsed, ensure_ascii=False)
        if not content:
            raise OllamaResponseError(
                "Ollama returned an empty or invalid message."
            )
        return content
