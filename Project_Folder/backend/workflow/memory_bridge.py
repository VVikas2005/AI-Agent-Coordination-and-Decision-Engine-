"""Connects the five-agent workflow to the database and memory layers.

One ``RunMemory`` is created per analysis request.  Persistence is best effort:
if MongoDB or PostgreSQL is unavailable the analysis still runs, a warning is
logged, and ``run_id`` stays ``None`` when the run could not be stored.
"""
from __future__ import annotations

import asyncio
import logging
from typing import Any, Callable, Optional

from database import postgre
from database.models import DatabaseError, new_id
from database.repository import trace, workflowruns
from memory import longterm, shared_memory, shortterm

logger = logging.getLogger(__name__)

_MAX_TEXT = 300
_schema_ready = False


def _short(value: Any) -> str:
    return " ".join(str(value or "").split())[:_MAX_TEXT]


async def _safe(action: str, func: Callable[..., Any], *args: Any, **kwargs: Any) -> tuple[bool, Any]:
    """Run a blocking storage call off-loop, logging expected persistence errors."""
    try:
        return True, await asyncio.to_thread(func, *args, **kwargs)
    except DatabaseError as error:  # storage must never break the analysis
        logger.warning("%s failed (%s)", action, type(error).__name__)
        return False, None


class RunMemory:
    def __init__(self, scenario: str, customer_id: Optional[str] = None) -> None:
        self.scenario = scenario
        self.customer_id = customer_id
        self._id = new_id("RUN")
        self._postgres_ok = False
        self._mongo_ok = False

    @property
    def run_id(self) -> Optional[str]:
        """The run id, only if the run was actually stored."""
        return self._id if self._postgres_ok else None

    @property
    def mongo_context_available(self) -> bool:
        """Whether shared MongoDB context was successfully loaded for this run."""
        return self._mongo_ok

    async def start(self) -> str:
        """Create the run record and return stored context for the agents."""
        global _schema_ready
        if postgre.is_enabled() and not _schema_ready:
            _schema_ready, _ = await _safe("init_schema", postgre.init_schema)
        if postgre.is_enabled() and _schema_ready:
            self._postgres_ok, _ = await _safe(
                "create_workflow_run", workflowruns.create_workflow_run,
                customer_id=self.customer_id, run_id=self._id,
                context={"scenario": self.scenario}, status="running")
        return await self._load_context()

    async def _load_context(self) -> str:
        lines: list[str] = []
        self._mongo_ok, policies = await _safe(
            "retrieve_policy", longterm.retrieve_policy, self.scenario, top_k=2)
        if not self._mongo_ok:
            return ""
        for policy in policies:
            lines.append(f"Policy {policy['policy_id']} ({_short(policy.get('title'))}): "
                         f"{_short(policy.get('content'))}")

        if self.customer_id:
            ok, history = await _safe(
                "get_relevant_history", longterm.get_relevant_history, self.customer_id, limit=3)
            if ok:
                if history["recent_activity"] or history["past_cases"]:
                    lines.append("Customer returns in the last 6 months: "
                                 f"{history['previous_returns_6m']}")
                for event in history["recent_activity"]:
                    lines.append(f"Customer event: {event.get('event_type')} "
                                 f"order={event.get('order_id')} "
                                 f"date={str(event.get('created_at'))[:10]}")
                for case in history["past_cases"]:
                    lines.append(f"Past case: {_short(case.get('summary'))}")
            ok, messages = await _safe(
                "get_recent_messages", shortterm.get_recent_messages, self.customer_id, limit=4)
            for message in (messages or []) if ok else []:
                lines.append(f"Earlier {message.get('role')} message: "
                             f"{_short(message.get('content'))}")
            await self._remember("customer", self.scenario)
        return "\n".join(lines)

    async def _remember(self, role: str, content: str) -> None:
        """Save a chat message (only for runs that name a customer)."""
        if self.customer_id and self._mongo_ok:
            await _safe("add_message", shortterm.add_message,
                        self.customer_id, self._id, role, content)

    async def record(self, step: int, agent_id: str, context: str, output: str) -> None:
        """Save one agent's output to shared memory and the decision trace."""
        await _safe("write_shared", shared_memory.write_shared,
                    self._id, agent_id, output, agent_id)
        if self._postgres_ok:
            await _safe("record_trace", trace.record_trace, self._id, step, agent_id,
                        {"scenario": self.scenario, "stored_context": context},
                        {"analysis": output})

    async def finish(self, recommendation: str) -> None:
        await self._remember("agent", recommendation)
        await self._close("completed")

    async def fail(self, error: BaseException) -> None:
        await self._close("failed", type(error).__name__)

    async def _close(self, status: str, error: Optional[str] = None) -> None:
        try:
            if self._postgres_ok:
                await _safe("persist_shared",
                            shared_memory.get_shared_memory().persist_to_workflow, self._id)
                await _safe("update_workflow_status", workflowruns.update_workflow_status,
                            self._id, status, error=error)
        finally:
            shared_memory.clear_shared(self._id)
