import os
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from dotenv import load_dotenv
from pydantic import BaseModel, Field, ValidationError

load_dotenv(Path(__file__).resolve().parents[2] / ".env")

DEFAULT_MODEL = "qwen2.5:3b"
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


class OllamaWorkflowOutput(BaseModel):
    plan: list[str] = Field(
        min_length=3,
        max_length=5,
        description="Three to five ordered, actionable steps; one concise sentence each.",
    )
    analysis: str = Field(
        min_length=1,
        max_length=500,
        description=(
            "At most two concise sentences assessing the options against the "
            "user's objective and constraints. Identify one key risk; do not invent facts."
        ),
    )
    recommendation: str = Field(
        min_length=1,
        max_length=900,
        description=(
            "A complete, request-specific answer in 3 to 5 short sentences. "
            "Respect the user's goal, deadline, and resource limits. Include "
            "concrete steps and metrics tied to the goal. Never invent statistics, "
            "benchmarks, percentages, or company capabilities; use only numbers "
            "stated in the request."
        ),
    )
    decision: str = Field(
        min_length=1,
        max_length=250,
        description=(
            "One concise sentence stating the chosen approach and why. Do not "
            "repeat the recommendation."
        ),
    )


class OllamaConfigurationError(Exception):
    pass


class OllamaServiceError(Exception):
    def __init__(self, message: str, status_code: int = 502):
        super().__init__(message)
        self.status_code = status_code


def get_ollama_model() -> str:
    return os.getenv("OLLAMA_MODEL", DEFAULT_MODEL).strip() or DEFAULT_MODEL


def get_ollama_base_url() -> str:
    base_url = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434").strip()
    try:
        parsed_url = urlsplit(base_url)
        hostname = parsed_url.hostname
        port = parsed_url.port
    except ValueError as exc:
        raise OllamaConfigurationError("OLLAMA_BASE_URL is not a valid URL.") from exc

    if (
        parsed_url.scheme != "http"
        or hostname not in LOCAL_HOSTS
        or port != 11434
        or parsed_url.path not in ("", "/")
        or parsed_url.username is not None
        or parsed_url.password is not None
        or parsed_url.query
        or parsed_url.fragment
    ):
        raise OllamaConfigurationError(
            "OLLAMA_BASE_URL must point to local Ollama at http://127.0.0.1:11434."
        )

    return base_url.rstrip("/")


def get_ollama_status() -> tuple[bool, str]:
    try:
        base_url = get_ollama_base_url()
    except OllamaConfigurationError as exc:
        return False, str(exc)

    try:
        with httpx.Client(timeout=3.0) as client:
            response = client.get(f"{base_url}/api/tags")
            response.raise_for_status()
            payload = response.json()
    except (httpx.ConnectError, httpx.TimeoutException):
        return False, "Ollama is not running. Start Ollama, then try again."
    except httpx.HTTPStatusError:
        return False, "Ollama is running but its local API returned an error."
    except ValueError:
        return False, "Ollama returned an invalid model list."

    models = payload.get("models")
    if not isinstance(models, list):
        return False, "Ollama returned an invalid model list."

    expected_model = get_ollama_model()
    if not any(
        isinstance(model, dict) and model.get("name") == expected_model
        for model in models
    ):
        return (
            False,
            f"Model {expected_model} is not downloaded. Run: ollama pull {expected_model}",
        )

    return True, f"Ollama ready - {expected_model}"


def generate_workflow_output(
    request: str,
    system_instruction: str,
) -> OllamaWorkflowOutput:
    base_url = get_ollama_base_url()
    model = get_ollama_model()
    try:
        with httpx.Client(timeout=120.0) as client:
            response = client.post(
                f"{base_url}/api/chat",
                json={
                    "model": model,
                    "messages": [
                        {"role": "system", "content": system_instruction},
                        {
                            "role": "user",
                            "content": (
                                f"Business request:\n<request>\n{request}\n</request>"
                            ),
                        },
                    ],
                    "format": OllamaWorkflowOutput.model_json_schema(),
                    "options": {
                        "temperature": 0.1,
                        "repeat_penalty": 1.15,
                        "num_predict": 768,
                    },
                    "stream": False,
                },
            )
            response.raise_for_status()
            payload = response.json()
    except (httpx.ConnectError, httpx.TimeoutException) as exc:
        raise OllamaServiceError(
            "Cannot reach local Ollama. Start Ollama and ensure the model is downloaded.",
            503,
        ) from exc
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 404:
            raise OllamaServiceError(
                f"Model {model} is missing. Run: ollama pull {model}",
                503,
            ) from exc
        raise OllamaServiceError(
            "Ollama could not complete the request.",
            502,
        ) from exc
    except ValueError as exc:
        raise OllamaServiceError("Ollama returned invalid JSON.") from exc

    try:
        content = payload["message"]["content"]
        return OllamaWorkflowOutput.model_validate_json(content)
    except (KeyError, TypeError) as exc:
        raise OllamaServiceError(
            "Ollama returned a response without message content."
        ) from exc
    except ValidationError as exc:
        raise OllamaServiceError(
            "Ollama returned a response that did not match the workflow format."
        ) from exc
