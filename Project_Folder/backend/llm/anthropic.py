import os

import httpx
from pydantic import ValidationError

from backend.llm.errors import LLMConfigurationError, LLMServiceError
from backend.llm.workflow_output import WorkflowModelOutput

DEFAULT_MODEL = "claude-sonnet-4-6"
API_URL = "https://api.anthropic.com/v1/messages"
API_VERSION = "2026-10-21"


class AnthropicConfigurationError(LLMConfigurationError):
    pass


class AnthropicServiceError(LLMServiceError):
    pass


def get_anthropic_model() -> str:
    return os.getenv("ANTHROPIC_MODEL", DEFAULT_MODEL).strip() or DEFAULT_MODEL


def get_anthropic_api_key() -> str:
    api_key = os.getenv("ANTHROPIC_API_KEY", "").strip()
    if not api_key:
        raise AnthropicConfigurationError(
            "Set ANTHROPIC_API_KEY in the backend .env file to use Anthropic Claude."
        )
    return api_key


def get_anthropic_status() -> tuple[bool, str]:
    try:
        get_anthropic_api_key()
    except AnthropicConfigurationError as exc:
        return False, str(exc)

    return (
        True,
        f"Anthropic API key configured for {get_anthropic_model()}; "
        "the API connection is checked when a workflow runs.",
    )


def _get_output_schema() -> dict:
    schema = WorkflowModelOutput.model_json_schema()

    def remove_unsupported_constraints(value):
        if isinstance(value, dict):
            for key in ("minItems", "maxItems", "minLength", "maxLength"):
                value.pop(key, None)
            for child in value.values():
                remove_unsupported_constraints(child)
        elif isinstance(value, list):
            for child in value:
                remove_unsupported_constraints(child)

    remove_unsupported_constraints(schema)
    schema["additionalProperties"] = False
    return schema


def generate_anthropic_workflow_output(
    request: str,
    system_instruction: str,
) -> WorkflowModelOutput:
    api_key = get_anthropic_api_key()
    model = get_anthropic_model()

    try:
        with httpx.Client(timeout=120.0) as client:
            response = client.post(
                API_URL,
                headers={
                    "x-api-key": api_key,
                    "anthropic-version": API_VERSION,
                    "content-type": "application/json",
                },
                json={
                    "model": model,
                    "max_tokens": 1200,
                    "system": system_instruction,
                    "messages": [
                        {
                            "role": "user",
                            "content": (
                                f"Business request:\n<request>\n{request}\n</request>"
                            ),
                        }
                    ],
                    "output_config": {
                        "format": {
                            "type": "json_schema",
                            "schema": _get_output_schema(),
                        }
                    },
                },
            )
            response.raise_for_status()
            payload = response.json()
    except httpx.RequestError as exc:
        raise AnthropicServiceError(
            "Cannot reach the Anthropic API. Check the network connection and try again.",
            503,
        ) from exc
    except httpx.HTTPStatusError as exc:
        status_code = exc.response.status_code
        if status_code in (401, 403):
            raise AnthropicServiceError(
                "Anthropic rejected the API key or account access. Check your API key and account.",
                503,
            ) from exc
        if status_code == 404:
            raise AnthropicServiceError(
                f"Anthropic could not find model {model}. Check ANTHROPIC_MODEL.",
                503,
            ) from exc
        if status_code == 429:
            raise AnthropicServiceError(
                "Anthropic rate limit reached. Wait briefly, then try again.",
                503,
            ) from exc
        raise AnthropicServiceError(
            f"Anthropic API request failed with status {status_code}.",
            502,
        ) from exc
    except ValueError as exc:
        raise AnthropicServiceError("Anthropic returned invalid JSON.") from exc

    try:
        content = payload["content"]
        text = next(
            block["text"]
            for block in content
            if isinstance(block, dict)
            and block.get("type") == "text"
            and isinstance(block.get("text"), str)
        )
    except (KeyError, StopIteration, TypeError) as exc:
        raise AnthropicServiceError(
            "Anthropic returned a response without text content."
        ) from exc

    try:
        return WorkflowModelOutput.model_validate_json(text)
    except ValidationError as exc:
        raise AnthropicServiceError(
            "Anthropic returned a response that did not match the workflow format."
        ) from exc
