"""PostgreSQL repository for per-agent decision traces."""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from database import postgre


def record_trace(
    run_id: str,
    step: Any,
    agent: str,
    input_data: Any = None,
    output_data: Any = None,
    status: str = "success",
) -> Dict[str, Any]:
    return postgre.insert_decision_trace(
        run_id,
        step,
        agent,
        input_data=input_data,
        output_data=output_data,
        status=status,
    )


def get_traces(
    run_id: str,
    agent: Optional[str] = None,
    status: Optional[str] = None,
    limit: Optional[int] = None,
) -> List[Dict[str, Any]]:
    return postgre.get_decision_traces(
        run_id,
        agent=agent,
        status=status,
        limit=limit,
    )
