import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import httpx
import pytest
from ollama import ResponseError

from backend.llm.ollama_client import (
    OllamaClient,
    OllamaHTTPError,
    OllamaResponseError,
    OllamaUnavailable,
)


@pytest.fixture
def client_and_model(monkeypatch):
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://ollama.test:11434/")
    monkeypatch.setenv("OLLAMA_MODEL", "test-model")
    monkeypatch.setenv("OLLAMA_TEMPERATURE", "0.2")
    monkeypatch.setenv("OLLAMA_FALLBACK_MODEL", "test-model")
    for role in ("PLANNING_MODEL", "RESEARCH_MODEL", "ANALYSIS_MODEL", "DECISION_MODEL", "RESPONSE_MODEL"):
        monkeypatch.setenv(role, "test-model")
    monkeypatch.setenv("OLLAMA_TIMEOUT_SECONDS", "30")
    model = SimpleNamespace(
        ainvoke=AsyncMock(
            return_value=SimpleNamespace(
                content="  generated response  ",
                response_metadata={"done_reason": "stop"},
            )
        )
    )
    with patch("backend.llm.ollama_client.ChatOllama", return_value=model) as factory:
        client = OllamaClient()

    factory.assert_called_once_with(
        model="test-model",
        base_url="http://ollama.test:11434",
        async_client_kwargs={"timeout": 30},
    )
    return client, model


def test_langchain_model_receives_prompts_and_generation_options(client_and_model) -> None:
    client, model = client_and_model

    result = asyncio.run(
        client.chat(
            system_prompt="system",
            user_prompt="scenario",
            num_predict=250,
        )
    )

    assert result == "generated response"
    model.ainvoke.assert_awaited_once_with(
        [("system", "system"), ("human", "scenario")],
        options={"temperature": 0.2, "num_predict": 250},
        stream=False,
    )


def test_http_errors_preserve_status_for_api_handling(client_and_model) -> None:
    client, model = client_and_model
    model.ainvoke.side_effect = ResponseError("model not found", status_code=404)

    with pytest.raises(OllamaHTTPError) as error:
        asyncio.run(
            client.chat(
                system_prompt="system",
                user_prompt="scenario",
                num_predict=250,
            )
        )

    assert error.value.status_code == 404


def test_connection_errors_are_reported_as_unavailable(client_and_model) -> None:
    client, model = client_and_model
    model.ainvoke.side_effect = httpx.ConnectError("connection refused")

    with pytest.raises(OllamaUnavailable):
        asyncio.run(
            client.chat(
                system_prompt="system",
                user_prompt="scenario",
                num_predict=250,
            )
        )


def test_output_limit_metadata_triggers_one_larger_retry(client_and_model) -> None:
    client, model = client_and_model
    model.ainvoke.side_effect = [
        SimpleNamespace(
            content="truncated",
            response_metadata={"done_reason": "length"},
        ),
        SimpleNamespace(
            content="complete",
            response_metadata={"done_reason": "stop"},
        ),
    ]

    result = asyncio.run(
        client.chat(
            system_prompt="system",
            user_prompt="scenario",
            num_predict=250,
        )
    )

    assert result == "complete"
    assert model.ainvoke.await_count == 2
    assert model.ainvoke.await_args_list[0].kwargs["options"]["num_predict"] == 250
    assert model.ainvoke.await_args_list[1].kwargs["options"]["num_predict"] == 500


def test_empty_langchain_response_is_rejected(client_and_model) -> None:
    client, model = client_and_model
    model.ainvoke.return_value = SimpleNamespace(
        content=" ",
        response_metadata={"done_reason": "stop"},
    )

    with pytest.raises(OllamaResponseError):
        asyncio.run(
            client.chat(
                system_prompt="system",
                user_prompt="scenario",
                num_predict=250,
            )
        )


def test_rate_limit_and_service_errors_retry_once(client_and_model) -> None:
    client, model = client_and_model
    model.ainvoke.side_effect = [
        ResponseError("rate limited", status_code=429),
        SimpleNamespace(
            content="retry succeeded",
            response_metadata={"done_reason": "stop"},
        ),
    ]

    result = asyncio.run(
        client.chat(
            system_prompt="system",
            user_prompt="scenario",
            num_predict=250,
        )
    )

    assert result == "retry succeeded"
    assert model.ainvoke.await_count == 2


def test_role_specific_models_are_configurable(monkeypatch) -> None:
    monkeypatch.setenv("OLLAMA_MODEL", "fallback-model")
    monkeypatch.delenv("RESEARCH_MODEL", raising=False)
    monkeypatch.setenv("PLANNING_MODEL", "planning-model")
    monkeypatch.setenv("ANALYSIS_MODEL", "analysis-model")

    with patch("backend.llm.ollama_client.ChatOllama", return_value=SimpleNamespace()):
        client = OllamaClient()

    assert client.model_for_role("planning") == "planning-model"
    assert client.model_for_role("research") == "fallback-model"
    assert client.model_for_role("analysis") == "analysis-model"


def test_transient_unavailable_error_retries_once(client_and_model) -> None:
    client, model = client_and_model
    model.ainvoke.side_effect = [
        httpx.ReadTimeout("read timed out"),
        SimpleNamespace(
            content="retry succeeded",
            response_metadata={"done_reason": "stop"},
        ),
    ]

    result = asyncio.run(
        client.chat(
            system_prompt="You are the Response Generation Agent",
            user_prompt="scenario",
            num_predict=250,
        )
    )

    assert result == "retry succeeded"
    assert model.ainvoke.await_count == 2


def test_reasoning_model_falls_back_when_primary_times_out(monkeypatch) -> None:
    monkeypatch.setenv("OLLAMA_MODEL", "qwen3:8b")
    monkeypatch.setenv("RESEARCH_MODEL", "qwen3:8b")
    monkeypatch.setenv("OLLAMA_FALLBACK_MODEL", "qwen2.5:1.5b")
    monkeypatch.setenv("OLLAMA_TIMEOUT_SECONDS", "30")

    primary = SimpleNamespace(
        ainvoke=AsyncMock(side_effect=httpx.ReadTimeout("read timed out"))
    )
    fallback = SimpleNamespace(
        ainvoke=AsyncMock(
            return_value=SimpleNamespace(
                content='{"known_evidence":[]}',
                response_metadata={"done_reason": "stop"},
            )
        )
    )

    with patch(
        "backend.llm.ollama_client.ChatOllama",
        side_effect=[primary, fallback],
    ):
        client = OllamaClient()
        result = asyncio.run(
            client.chat(
                system_prompt="You are the Research Agent",
                user_prompt="scenario",
                num_predict=250,
            )
        )

    assert result == '{"known_evidence":[]}'
    assert client.used_models["research"] == "qwen2.5:1.5b"
