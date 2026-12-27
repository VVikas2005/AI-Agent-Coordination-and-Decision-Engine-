from fastapi.testclient import TestClient

from backend.main import _cors_origins, app


def test_default_cors_origins_include_local_frontend() -> None:
    assert "http://localhost:5173" in _cors_origins()
    assert "http://127.0.0.1:5173" in _cors_origins()


def test_cors_origins_env_adds_custom_domains(monkeypatch) -> None:
    monkeypatch.setenv(
        "CORS_ORIGINS",
        "https://app.example.com, https://staging.example.com/",
    )
    origins = _cors_origins()
    assert "https://app.example.com" in origins
    assert "https://staging.example.com" in origins
    assert "http://localhost:5173" in origins


def test_cloudflare_pages_origin_is_allowed() -> None:
    client = TestClient(app)
    response = client.options(
        "/health",
        headers={
            "Origin": "https://my-pages-project.pages.dev",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert response.status_code == 200
    assert (
        response.headers["access-control-allow-origin"]
        == "https://my-pages-project.pages.dev"
    )
