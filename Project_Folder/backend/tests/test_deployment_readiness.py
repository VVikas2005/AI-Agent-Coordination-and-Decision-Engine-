import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

from backend.llm.ollama_client import OllamaClient, OllamaUnavailable
from backend.main import app
from db import mongo


def test_root_supports_get_and_head() -> None:
    client = TestClient(app)
    get_res = client.get("/")
    head_res = client.head("/")
    assert get_res.status_code == 200
    assert head_res.status_code == 200
    assert "message" in get_res.json()


def test_health_returns_200_for_get_and_head_when_ready(monkeypatch) -> None:
    monkeypatch.setattr("backend.main.check_connection", lambda: (True, None))
    monkeypatch.setattr("backend.main.ensure_app_database", lambda state: setattr(state, "memory_ready", True))
    client = TestClient(app)
    app.state.memory_ready = True

    get_res = client.get("/health")
    head_res = client.head("/health")

    assert get_res.status_code == 200
    assert head_res.status_code == 200
    body = get_res.json()
    assert body["status"] == "healthy"
    assert body["mongodb"] == "connected"
    assert body["memory_ready"] is True
    assert "ai" in body


def test_health_returns_503_when_mongodb_unavailable(monkeypatch) -> None:
    monkeypatch.setattr(
        "backend.main.check_connection",
        lambda: (False, "MONGODB_URI is not set in production."),
    )
    client = TestClient(app)
    app.state.memory_ready = False

    get_res = client.get("/health")
    head_res = client.head("/health")

    assert get_res.status_code == 503
    assert head_res.status_code == 503
    body = get_res.json()
    assert body["status"] == "unhealthy"
    assert body["mongodb"] == "unavailable"
    assert body["memory_ready"] is False
    assert "error" in body


def test_mongo_production_rejects_missing_and_localhost_uri(monkeypatch) -> None:
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.delenv("MONGODB_URI", raising=False)
    monkeypatch.delenv("MONGO_URI", raising=False)

    with pytest.raises(mongo.StorageError, match="not set in production"):
        mongo.get_uri()

    monkeypatch.setenv("MONGODB_URI", "mongodb://127.0.0.1:27017")
    with pytest.raises(mongo.StorageError, match="localhost in production"):
        mongo.get_uri()


def test_mongo_local_dev_keeps_localhost_default(monkeypatch) -> None:
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.delenv("RENDER", raising=False)
    monkeypatch.delenv("MONGODB_URI", raising=False)
    monkeypatch.delenv("MONGO_URI", raising=False)

    assert mongo.get_uri() == "mongodb://127.0.0.1:27017"


def test_mongo_atlas_srv_sets_tls_ca_file() -> None:
    kwargs = mongo._build_client_kwargs("mongodb+srv://user:pass@cluster.mongodb.net/", 10000)
    assert kwargs["serverSelectionTimeoutMS"] == 10000
    assert "tlsCAFile" in kwargs


def test_ollama_api_key_sets_bearer_header(monkeypatch) -> None:
    monkeypatch.setenv("OLLAMA_BASE_URL", "https://ollama.example.com")
    monkeypatch.setenv("OLLAMA_API_KEY", "test-token")
    monkeypatch.setenv("OLLAMA_MODEL", "qwen2.5:1.5b")
    monkeypatch.setenv("OLLAMA_TIMEOUT_SECONDS", "60")
    model = SimpleNamespace(ainvoke=AsyncMock())

    with patch("backend.llm.ollama_client.ChatOllama", return_value=model) as factory:
        client = OllamaClient()

    factory.assert_called_once_with(
        model="qwen2.5:1.5b",
        base_url="https://ollama.example.com",
        async_client_kwargs={
            "timeout": 60,
            "headers": {"Authorization": "Bearer test-token"},
        },
    )
    assert client.public_status()["auth_header_configured"] is True


def test_ollama_production_fails_fast_without_cloud_url(monkeypatch) -> None:
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.delenv("OLLAMA_BASE_URL", raising=False)
    model = SimpleNamespace(ainvoke=AsyncMock())

    with patch("backend.llm.ollama_client.ChatOllama", return_value=model):
        client = OllamaClient()

    assert client.public_status()["configured"] is False
    with pytest.raises(OllamaUnavailable, match="not accessible from Render"):
        asyncio.run(
            client.chat(system_prompt="sys", user_prompt="hello", num_predict=100)
        )
    model.ainvoke.assert_not_awaited()


def test_cors_allows_live_cloudflare_pages_origin() -> None:
    client = TestClient(app)
    origin = "https://development-of-enterprise-workflow-platform-with-decision.pages.dev"
    res = client.options(
        "/health",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "GET",
        },
    )
    assert res.status_code == 200
    assert res.headers["access-control-allow-origin"] == origin
