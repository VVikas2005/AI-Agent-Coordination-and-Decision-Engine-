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
    monkeypatch.setenv("OLLAMA_TEMPERATURE", "0.2")
    monkeypatch.setenv("OLLAMA_FALLBACK_MODEL", "test-model")
    for role in ("PLANNING_MODEL", "RESEARCH_MODEL", "ANALYSIS_MODEL", "DECISION_MODEL", "RESPONSE_MODEL"):
        monkeypatch.setenv(role, "test-model")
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


def test_output_limit_with_complete_json_is_accepted_without_retry(client_and_model) -> None:
    client, model = client_and_model
    model.astream.return_value = _async_chunks(
        [
            SimpleNamespace(
                content='{"objective": "Test", "facts": [1]}\nExtra trailing prose.',
                response_metadata={"done_reason": "length"},
            )
        ]
    )

    result = asyncio.run(
        client.chat(system_prompt="system", user_prompt="scenario", num_predict=250)
    )

    assert '"objective": "Test"' in result
    assert model.astream.call_count == 1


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


def test_rate_limit_and_service_errors_retry_once(client_and_model) -> None:
    client, model = client_and_model
    call_count = 0
    async def _boom(*args, **kwargs):
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            raise ResponseError("rate limited", status_code=429)
            yield
        yield SimpleNamespace(
            content="retry succeeded",
            response_metadata={"done_reason": "stop"},
        )
    model.astream.side_effect = _boom

    result = asyncio.run(
        client.chat(
            system_prompt="system",
            user_prompt="scenario",
            num_predict=250,
        )
    )

    assert result == "retry succeeded"


def test_524_proxy_timeout_retries_once(client_and_model) -> None:
    client, model = client_and_model
    call_count = 0

    async def _boom(*args, **kwargs):
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            raise ResponseError("origin response timeout", status_code=524)
            yield
        yield SimpleNamespace(
            content="retry succeeded",
            response_metadata={"done_reason": "stop"},
        )

    model.astream.side_effect = _boom

    result = asyncio.run(
        client.chat(
            system_prompt="system",
            user_prompt="scenario",
            num_predict=250,
        )
    )

    assert result == "retry succeeded"
    assert call_count == 2


def test_concurrent_chat_calls_do_not_overlap(client_and_model) -> None:
    client, model = client_and_model
    active = 0
    max_active = 0

    async def _slow_stream(*args, **kwargs):
        nonlocal active, max_active
        active += 1
        max_active = max(max_active, active)
        await asyncio.sleep(0.05)
        active -= 1
        yield SimpleNamespace(
            content="ok",
            response_metadata={"done_reason": "stop"},
        )

    model.astream.side_effect = _slow_stream

    async def _run():
        return await asyncio.gather(
            client.chat(system_prompt="system", user_prompt="a", num_predict=100),
            client.chat(system_prompt="system", user_prompt="b", num_predict=100),
        )

    assert asyncio.run(_run()) == ["ok", "ok"]
    assert max_active == 1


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
    call_count = 0
    async def _boom(*args, **kwargs):
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            raise httpx.ReadTimeout("read timed out")
            yield
        yield SimpleNamespace(
            content="retry succeeded",
            response_metadata={"done_reason": "stop"},
        )
    model.astream.side_effect = _boom

    result = asyncio.run(
        client.chat(
            system_prompt="You are the Response Generation Agent",
            user_prompt="scenario",
            num_predict=250,
        )
    )

    assert result == "retry succeeded"
    assert model.astream.call_count >= 1


def test_reasoning_model_falls_back_when_primary_times_out(monkeypatch) -> None:
    monkeypatch.setenv("OLLAMA_MODEL", "qwen3:8b")
    monkeypatch.setenv("RESEARCH_MODEL", "qwen3:8b")
    monkeypatch.setenv("OLLAMA_FALLBACK_MODEL", "qwen2.5:1.5b")
    monkeypatch.setenv("OLLAMA_TIMEOUT_SECONDS", "30")

    async def _primary_stream(*args, **kwargs):
        raise httpx.ReadTimeout("read timed out")
        yield
    primary = SimpleNamespace(astream=MagicMock(side_effect=_primary_stream))
    fallback = SimpleNamespace(
        astream=MagicMock(
            return_value=_async_chunks(
                [
                    SimpleNamespace(
                        content='{"known_evidence":[]}',
                        response_metadata={"done_reason": "stop"},
                    )
                ]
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
