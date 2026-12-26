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


def test_explicit_model_overrides_environment_model(monkeypatch) -> None:
    monkeypatch.setenv("OLLAMA_MODEL", "qwen2.5:1.5b")

    with patch("backend.llm.ollama_client.ChatOllama", return_value=SimpleNamespace()):
        client = OllamaClient(model="deepseek-r1:8b")

    assert client.model == "deepseek-r1:8b"


@pytest.fixture
def client_and_model(monkeypatch):
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://ollama.test:11434/")
    monkeypatch.setenv("OLLAMA_MODEL", "test-model")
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
