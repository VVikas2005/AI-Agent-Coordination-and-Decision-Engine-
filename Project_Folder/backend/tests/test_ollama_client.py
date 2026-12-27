import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest
from ollama import ResponseError

from backend.llm.ollama_client import (
    OllamaClient,
    OllamaHTTPError,
    OllamaResponseError,
    OllamaUnavailable,
)


def _async_chunks(chunks):
    async def _gen():
        for chunk in chunks:
            yield chunk
    return _gen()


@pytest.fixture
def client_and_model(monkeypatch):
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://ollama.test:11434/")
    monkeypatch.setenv("OLLAMA_MODEL", "test-model")
    monkeypatch.setenv("OLLAMA_TIMEOUT_SECONDS", "30")
    monkeypatch.delenv("OLLAMA_API_KEY", raising=False)
    model = SimpleNamespace(
        astream=MagicMock(
            return_value=_async_chunks(
                [
                    SimpleNamespace(
                        content="  generated response  ",
                        response_metadata={"done_reason": "stop"},
                    )
                ]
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
    model.astream.assert_called_once_with(
        [("system", "system"), ("human", "scenario")],
        options={"temperature": 0.2, "num_predict": 250},
    )


def test_http_errors_preserve_status_for_api_handling(client_and_model) -> None:
    client, model = client_and_model

    async def _boom(*args, **kwargs):
        raise ResponseError("model not found", status_code=404)
        yield  # pragma: no cover

    model.astream.side_effect = _boom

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

    async def _boom(*args, **kwargs):
        raise httpx.ConnectError("connection refused")
        yield  # pragma: no cover

    model.astream.side_effect = _boom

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
    model.astream.side_effect = [
        _async_chunks(
            [SimpleNamespace(content="truncated", response_metadata={"done_reason": "length"})]
        ),
        _async_chunks(
            [SimpleNamespace(content="complete", response_metadata={"done_reason": "stop"})]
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
    assert model.astream.call_count == 2
    assert model.astream.call_args_list[0].kwargs["options"]["num_predict"] == 250
    assert model.astream.call_args_list[1].kwargs["options"]["num_predict"] == 500


def test_empty_langchain_response_is_rejected(client_and_model) -> None:
    client, model = client_and_model
    model.astream.return_value = _async_chunks(
        [SimpleNamespace(content=" ", response_metadata={"done_reason": "stop"})]
    )

    with pytest.raises(OllamaResponseError):
        asyncio.run(
            client.chat(
                system_prompt="system",
                user_prompt="scenario",
                num_predict=250,
            )
        )
