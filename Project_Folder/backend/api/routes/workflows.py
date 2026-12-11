from fastapi import APIRouter, HTTPException

from backend.api.schemas.workflow import WorkflowRequest, WorkflowResponse
from backend.llm.errors import LLMConfigurationError, LLMServiceError
from backend.workflow.engine import run_workflow

router = APIRouter(prefix="/api/workflows", tags=["workflows"])


@router.post("/run", response_model=WorkflowResponse)
def run_workflow_endpoint(workflow_request: WorkflowRequest) -> WorkflowResponse:
    try:
        return run_workflow(workflow_request)
    except LLMConfigurationError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except LLMServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
