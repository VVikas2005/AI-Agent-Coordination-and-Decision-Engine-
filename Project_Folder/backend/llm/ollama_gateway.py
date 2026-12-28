import hmac
import os

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, StreamingResponse
from starlette.background import BackgroundTask

app = FastAPI(
    title="Private Ollama Gateway",
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)

OLLAMA_URL = "http://127.0.0.1:11434"
MAX_BODY_SIZE = 8 * 1024 * 1024

ALLOWED_ENDPOINTS = {
    ("GET", "api/tags"),
    ("GET", "api/version"),
    ("GET", "api/ps"),
    ("POST", "api/chat"),
    ("POST", "api/show"),
}


async def _close_stream(upstream: httpx.Response, client: httpx.AsyncClient) -> None:
    await upstream.aclose()
    await client.aclose()


@app.api_route("/{path:path}", methods=["GET", "POST"])
async def proxy_ollama(path: str, request: Request):
    token = os.getenv("OLLAMA_API_KEY", "").strip()

    if not token:
        return JSONResponse(
            status_code=503,
            content={"detail": "Gateway authentication is not configured."},
        )

    supplied = request.headers.get("authorization", "")
    expected = f"Bearer {token}"

    if not hmac.compare_digest(supplied, expected):
        return JSONResponse(
            status_code=401,
            content={"detail": "Unauthorized"},
        )

    if (request.method, path) not in ALLOWED_ENDPOINTS:
        return JSONResponse(
            status_code=404,
            content={"detail": "Endpoint not allowed"},
        )

    body = await request.body()

    if len(body) > MAX_BODY_SIZE:
        return JSONResponse(
            status_code=413,
            content={"detail": "Request body too large"},
        )

    headers = {
        "Accept": "application/json",
        "Content-Type": request.headers.get(
            "content-type", "application/json"
        ),
    }

    try:
        client = httpx.AsyncClient(
            timeout=httpx.Timeout(600.0, connect=10.0),
            trust_env=False,
        )
        try:
            upstream = await client.send(
                client.build_request(
                    method=request.method,
                    url=f"{OLLAMA_URL}/{path}",
                    content=body if body else None,
                    headers=headers,
                ),
                stream=True,
            )
        except (httpx.TimeoutException, httpx.HTTPError):
            await client.aclose()
            raise

        return StreamingResponse(
            upstream.aiter_raw(),
            status_code=upstream.status_code,
            headers={
                "content-type": upstream.headers.get(
                    "content-type", "application/json"
                )
            },
            background=BackgroundTask(
                _close_stream,
                upstream,
                client,
            ),
        )

    except httpx.TimeoutException:
        return JSONResponse(
            status_code=504,
            content={"detail": "Local Ollama request timed out"},
        )

    except httpx.HTTPError:
        return JSONResponse(
            status_code=502,
            content={"detail": "Could not connect to local Ollama"},
        )
