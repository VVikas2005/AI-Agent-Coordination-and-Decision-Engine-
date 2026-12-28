from fastapi.testclient import TestClient

from backend.llm import ollama_gateway


class FakeUpstreamResponse:
    status_code = 200
    headers = {"content-type": "application/x-ndjson"}

    async def aiter_raw(self):
        yield b'{"response":"hel'
        yield b'lo"}\n'

    async def aclose(self):
        pass


class FakeAsyncClient:
    def __init__(self, *args, **kwargs):
        self.upstream = FakeUpstreamResponse()

    def build_request(self, *args, **kwargs):
        return object()

    async def send(self, request, stream=False):
        assert stream is True
        return self.upstream

    async def aclose(self):
        pass


def test_gateway_streams_ollama_response(monkeypatch) -> None:
    monkeypatch.setenv("OLLAMA_API_KEY", "test-token")
    monkeypatch.setattr(ollama_gateway.httpx, "AsyncClient", FakeAsyncClient)

    with TestClient(ollama_gateway.app) as client:
        response = client.post(
            "/api/chat",
            headers={"Authorization": "Bearer test-token"},
            json={"model": "test-model"},
        )

    assert response.status_code == 200
    assert response.content == b'{"response":"hello"}\n'
