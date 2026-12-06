"""Finance escalation tool.

Owner: Tool Developer

Records a PENDING approval request for Finance. It never approves or
rejects anything: a human decides through the approval workflow.
"""

from __future__ import annotations

import logging
from typing import Optional

from app.schemas.common import ToolResponse
from app.common.exceptions import ToolError
from app.tools.tool_wrapper import require_id, require_text, safe_tool
from db.repository import approval as approval_repository

try:  # file name casing differs between the repo docs and the code
    from db.repository import Workflowruns as workflow_repository
except ImportError:
    from db.repository import workflowruns as workflow_repository

logger = logging.getLogger(__name__)

FINANCE_REQUEST_TYPE = "finance_escalation"


@safe_tool("escalate_to_finance")
def escalate_to_finance(
    run_id: str, reason: str, order_id: Optional[str] = None
) -> ToolResponse:
    """Create a pending Finance approval request for a workflow run.

    order_id is optional but recommended: it ties the approval to one order,
    so an approval for one order cannot be used for another.
    """
    run_id = require_id(run_id, "run_id")
    reason = require_text(reason, "reason", max_len=500)
    if order_id is not None:
        order_id = require_id(order_id, "order_id")

    run = workflow_repository.get_workflow_run(run_id)
    if run is None:
        raise ToolError("Workflow run not found.")

    # Duplicate protection: same run + same order + same reason.
    for approval in approval_repository.get_approvals_for_run(run_id, status="pending"):
        details = approval.get("details")
        if (
            approval.get("request_type") == FINANCE_REQUEST_TYPE
            and isinstance(details, dict)
            and details.get("reason") == reason
            and details.get("order_id") == order_id
        ):
            return ToolResponse.ok({
                "approval_id": approval.get("approval_id"),
                "run_id": run_id,
                "status": approval.get("status"),
                "created": False,
                "message": "Finance escalation already pending.",
            })

    approval = approval_repository.create_approval_request(
        run_id=run_id,
        request_type=FINANCE_REQUEST_TYPE,
        details={"reason": reason, "order_id": order_id},
        requested_by="tool:escalate_to_finance",
        customer_id=run.get("customer_id"),
    )

    logger.info("Finance escalation created. run_id=%s", run_id)

    return ToolResponse.ok({
        "approval_id": approval.get("approval_id"),
        "run_id": run_id,
        "status": approval.get("status"),
        "created": True,
        "message": "Finance escalation recorded. Waiting for a human decision.",
    })