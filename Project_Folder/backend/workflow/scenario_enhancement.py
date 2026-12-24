from __future__ import annotations

from typing import Any

from backend.llm.ollama_client import OllamaClient
from backend.workflow.json_utils import as_list, as_text, extract_json_object

ENHANCEMENT_SYSTEM_PROMPT = (
    "You are a Scenario Enhancement Assistant in an enterprise decision-support system. "
    "Rewrite the user's scenario into a clearer, more complete professional narrative "
    "while preserving the original meaning exactly.\n"
    "Rules:\n"
    "- Use only information explicitly present in the scenario.\n"
    "- Do NOT add facts, dates, costs, numbers, sources, approvals, stakeholders, "
    "causes, risks, or recommendations.\n"
    "- Do NOT solve the decision and do NOT recommend an option.\n"
    "- Do NOT claim external research or verification was performed.\n"
    "- Preserve the objective, deadline, budget, constraints, known facts, and "
    "stakeholders when they are present.\n"
    "- Make vague wording clearer without changing its meaning.\n"
    "- List missing information that would help a later decision, but do not fill it in.\n"
    "- Return ONLY valid JSON with keys: enhanced_scenario (string), facts (string[]), "
    "assumptions (string[]), missing_information (string[]), note (string).\n"
    "The assumptions array must contain only ambiguities noticed in the input, never "
    "invented facts. Keep the note short."
)


async def enhance_scenario_text(
    scenario: str, client: OllamaClient
) -> dict[str, Any]:
    """Rewrite a scenario clearly without adding new information."""
    raw = await client.chat(
        system_prompt=ENHANCEMENT_SYSTEM_PROMPT,
        user_prompt=f"Scenario to enhance:\n{scenario}",
        num_predict=700,
    )

    parsed = extract_json_object(raw)
    if parsed is None:
        fallback = as_text(raw).strip()
        return {
            "enhanced_scenario": fallback[:4000] or scenario,
            "facts": [],
            "assumptions": [],
            "missing_information": [],
            "note": (
                "The model returned unstructured text. Review it carefully before "
                "running the agents."
            ),
        }

    enhanced = as_text(
        parsed.get("enhanced_scenario")
        or parsed.get("enhanced")
        or parsed.get("scenario"),
        scenario,
    ).strip()
    if len(enhanced) > 4000:
        enhanced = enhanced[:3997] + "..."

    note = as_text(parsed.get("note"))
    if not note:
        note = "AI-enhanced wording only. Verify the text before running the agents."

    return {
        "enhanced_scenario": enhanced,
        "facts": as_list(parsed.get("facts"), limit=20),
        "assumptions": as_list(parsed.get("assumptions"), limit=20),
        "missing_information": as_list(parsed.get("missing_information"), limit=20),
        "note": note,
    }
