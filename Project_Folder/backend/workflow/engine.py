from uuid import uuid4

from backend.agents.analyst import ANALYSIS_INSTRUCTION
from backend.agents.decision_maker import DECISION_INSTRUCTION
from backend.agents.planner import PLANNING_INSTRUCTION
from backend.agents.researcher import RESEARCH_REPORT
from backend.api.schemas.workflow import WorkflowRequest, WorkflowResponse, WorkflowStep
from backend.llm.ollama import generate_workflow_output, get_ollama_model


def run_workflow(workflow_request: WorkflowRequest) -> WorkflowResponse:
    request = workflow_request.request
    result = generate_workflow_output(
        request,
        "\n\n".join(
            [
                PLANNING_INSTRUCTION,
                ANALYSIS_INSTRUCTION,
                DECISION_INSTRUCTION,
                "Return the requested plan, analysis, decision summary, and "
                "final recommendation. The research limitation is supplied "
                "separately; do not invent research findings. "
                "Follow the user's explicit goal, deadlines, and resource "
                "constraints exactly. Do not present research as completed when "
                "no sources were checked. Suggest only relevant success metrics; "
                "never invent statistics, benchmarks, percentages, or company "
                "capabilities. Use only numbers stated in the request. Keep "
                "fields concise, and make the decision summary distinct from the "
                "final recommendation.",
            ]
        ),
    )

    steps = [
        WorkflowStep(
            agent="Planning Agent",
            status="completed",
            detail="; ".join(result.plan),
        ),
        WorkflowStep(
            agent="Research Agent",
            status="completed",
            detail=RESEARCH_REPORT,
        ),
        WorkflowStep(
            agent="Analysis Agent",
            status="completed",
            detail=result.analysis,
        ),
        WorkflowStep(
            agent="Decision Agent",
            status="completed",
            detail=result.decision,
        ),
    ]

    return WorkflowResponse(
        workflow_id=str(uuid4()),
        status="completed",
        mode="ollama",
        model=get_ollama_model(),
        request=request,
        recommendation=result.recommendation,
        steps=steps,
        limitations=(
            "This response was generated locally by Ollama in one model call. "
            "The Research Agent reports evidence limits; it does not access web "
            "sources or company systems. "
            "Verify assumptions and proposed actions before acting."
        ),
    )
