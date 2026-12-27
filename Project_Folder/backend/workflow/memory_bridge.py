from __future__ import annotations

import asyncio
import logging
import uuid
from functools import partial
from typing import Any

from database import postgre
from db.repository import longterm, trace, workflowruns
from db.repository.shared_memory import shared_memory

logger = logging.getLogger(__name__)

_schema_ready = False


class RunMemory:
    def __init__(self, scenario: str, customer_id: str | None = None) -> None:
        self.scenario = scenario
        self.customer_id = customer_id
        self._id = "RUN-" + uuid.uuid4().hex[:12].upper()
        self.run_id: str | None = None
        self.mongo_context_available = False

    async def start(self) -> str:
        global _schema_ready
        context_parts: list[str] = []
        if postgre.is_enabled():
            try:
                if not _schema_ready:
                    postgre.init_schema()
                    _schema_ready = True
                workflowruns.create_workflow_run(
                    run_id=self._id,
                    customer_id=self.customer_id,
                    context={"scenario": self.scenario, "status": "running"},
                    status="running",
                )
                self.run_id = self._id
            except Exception as error:
                logger.warning("PostgreSQL workflow memory unavailable: %s", error)
                self.run_id = None

        try:
            policies = await asyncio.get_running_loop().run_in_executor(
                None, longterm.retrieve_policy, self.scenario, self.customer_id
            )
            if policies:
                self.mongo_context_available = True
                context_parts.extend(
                    f"- {policy.get('policy_id', 'POLICY')}: "
                    f"{policy.get('title', '')} {policy.get('content', '')}".strip()
                    for policy in policies
                    if isinstance(policy, dict)
                )
        except Exception as error:
            logger.warning("Long-term memory unavailable: %s", error)

        return "\n".join(context_parts)

    async def record(self, step: int, agent_id: str, input_data: Any, output_data: Any) -> None:
        if not self.run_id:
            return
        try:
            await asyncio.get_running_loop().run_in_executor(
                None,
                trace.record_trace,
                self.run_id,
                step,
                agent_id,
                input_data,
                output_data,
                "success",
            )
        except Exception as error:
            logger.warning("Could not record agent trace %s/%s: %s", agent_id, step, error)

    async def finish(self, recommendation: str) -> None:
        if not self.run_id:
            return
        try:
            await asyncio.get_running_loop().run_in_executor(
                None,
                partial(
                    workflowruns.update_workflow_status,
                    self.run_id,
                    "completed",
                    current_step="response",
                    context={"recommendation": recommendation},
                ),
            )
            shared_memory.write(
                self.run_id,
                "recommendation",
                recommendation,
            )
        except Exception as error:
            logger.warning("Could not finish workflow memory: %s", error)
