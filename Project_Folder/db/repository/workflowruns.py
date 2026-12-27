from typing import Any

from database.postgre import (
    fetch_one,
    execute,
    to_json,
)


def create_workflow_run(*, run_id: str, customer_id: str | None = None, context: Any = None, status: str = "created", **_: Any) -> dict:
    row = fetch_one(
        """
        INSERT INTO workflow_runs (run_id, customer_id, status, current_step, context)
        VALUES (%s, %s, %s, %s, %s)
        ON CONFLICT (run_id) DO UPDATE SET
            customer_id = EXCLUDED.customer_id,
            status = EXCLUDED.status,
            context = EXCLUDED.context,
            updated_at = now()
        RETURNING run_id, customer_id, status, context
        """,
        (run_id, customer_id, status, None, to_json(context)),
    )
    return row or {}


def update_workflow_status(run_id: str, status: str, **kwargs: Any) -> dict:
    row = fetch_one(
        """
        UPDATE workflow_runs
        SET status = %s,
            current_step = %s,
            context = COALESCE(%s::jsonb, context),
            error = %s,
            completed_at = CASE WHEN %s IN ('completed', 'failed') THEN now() ELSE completed_at END,
            updated_at = now()
        WHERE run_id = %s
        RETURNING run_id, customer_id, status, current_step, context
        """,
        (
            status,
            kwargs.get("current_step"),
            to_json(kwargs.get("context")) if kwargs.get("context") is not None else None,
            kwargs.get("error"),
            status,
            run_id,
        ),
    )
    return row or {}
