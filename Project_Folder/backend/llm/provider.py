import os

from backend.llm.anthropic import (
    generate_anthropic_workflow_output,
    get_anthropic_model,
    get_anthropic_status,
)
from backend.llm.errors import LLMConfigurationError
from backend.llm.ollama import (
    generate_workflow_output as generate_ollama_workflow_output,
    get_ollama_model,
    get_ollama_status,
)
from backend.llm.workflow_output import WorkflowModelOutput

DEFAULT_PROVIDER = "anthropic"


def get_llm_provider() -> str:
    provider = os.getenv("LLM_PROVIDER", DEFAULT_PROVIDER).strip().lower()
    if provider not in {"anthropic", "ollama"}:
        raise LLMConfigurationError(
            "LLM_PROVIDER must be either 'anthropic' or 'ollama'."
        )
    return provider


def get_llm_model() -> str:
    if get_llm_provider() == "anthropic":
        return get_anthropic_model()
    return get_ollama_model()


def get_llm_health() -> tuple[str, str, bool, str]:
    try:
        provider = get_llm_provider()
    except LLMConfigurationError as exc:
        return (
            os.getenv("LLM_PROVIDER", "").strip().lower() or "unknown",
            "",
            False,
            str(exc),
        )

    if provider == "anthropic":
        ready, message = get_anthropic_status()
        model = get_anthropic_model()
    else:
        ready, message = get_ollama_status()
        model = get_ollama_model()

    return provider, model, ready, message


def generate_workflow_output(
    request: str,
    system_instruction: str,
) -> WorkflowModelOutput:
    if get_llm_provider() == "anthropic":
        return generate_anthropic_workflow_output(request, system_instruction)
    return generate_ollama_workflow_output(request, system_instruction)
