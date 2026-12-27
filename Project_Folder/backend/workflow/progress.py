"""Execution progress for live monitoring, history and replay.

The running process keeps the current state in memory and writes it through to
MongoDB, so it survives restarts. Intermediate outputs are stored apart from the
events and are only returned when the caller says the review gate allows it.
"""
import asyncio
import copy
import logging
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone

from starlette.concurrency import run_in_threadpool

from backend.workflow.orchestration import NODE_BY_ID, NODES
from db.mongo import StorageError
from db.repository import scenario_runs
from db.repository.scenario_runs import ExecutionBusy
from db.repository.tool_executions import redact

logger = logging.getLogger(__name__)

HEARTBEAT_SECONDS = 5
MAX_OUTPUT = 20000
_STORED = ("agents", "conditions", "events", "outputs", "status", "attempt",
           "run_id", "scenario", "started_at", "finished_at")
# One thread, so writes of one execution are applied in the order they happened.
_writer = ThreadPoolExecutor(max_workers=1, thread_name_prefix="progress-writer")
_subscribers: dict[str, set] = {}
_owned: ContextVar[dict | None] = ContextVar("progress_owned", default=None)
_runs: dict[tuple[str, str], dict] = {}
_current: ContextVar[dict | None] = ContextVar("progress_run", default=None)
# Each concurrent asyncio task gets its own copy, so retries land on the right step.
_node_id: ContextVar[str | None] = ContextVar("progress_node", default=None)
_MAX_RUNS = 200


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _new_run() -> dict:
    return {"agents": {}, "conditions": {}, "events": [], "outputs": {}}


@contextmanager
def subscribe(user_id: str):
    """An event that is set whenever one of this user's executions changes."""
    waiter = (asyncio.get_running_loop(), asyncio.Event())
    _subscribers.setdefault(user_id, set()).add(waiter)
    try:
        yield waiter[1]
    finally:
        _subscribers.get(user_id, set()).discard(waiter)
        if not _subscribers.get(user_id):
            _subscribers.pop(user_id, None)


def _notify(user_id: str) -> None:
    for loop, event in list(_subscribers.get(user_id, ())):
        if not loop.is_closed():
            loop.call_soon_threadsafe(event.set)


def _write(run: dict) -> None:
    run["queued"] = False  # cleared first, so a later change queues another write
    try:
        scenario_runs.save_execution_state(run["user_id"], run["request_id"], run["attempt"], run["latest"])
    except Exception as error:  # noqa: BLE001 - recording never breaks an analysis
        logger.warning("Execution progress not saved: %s", type(error).__name__)


def _persist(run: dict) -> None:
    run["latest"] = copy.deepcopy({key: run[key] for key in _STORED if key in run})
    if not run.get("queued"):
        run["queued"] = True
        _writer.submit(_write, run)


def _changed(run: dict) -> None:
    if run.get("persist"):
        _persist(run)
    if run.get("user_id"):
        _notify(run["user_id"])


async def flush(timeout: float = 5.0) -> None:
    """Wait until queued progress writes have been applied."""
    if _owned.get() is None:
        return
    try:
        await asyncio.wait_for(asyncio.wrap_future(_writer.submit(lambda: None)), timeout)
    except asyncio.TimeoutError:
        logger.warning("Execution progress is still being saved")


async def _heartbeat(run: dict) -> None:
    while True:
        await asyncio.sleep(HEARTBEAT_SECONDS)
        _persist(run)


def _make_room() -> None:
    while len(_runs) >= _MAX_RUNS:
        idle = next((key for key, run in _runs.items() if not run.get("live")), None)
        if idle is None:
            return
        _runs.pop(idle)


async def open_execution(user_id: str, request_id: str, scenario: str) -> None:
    """Start a persisted execution. Raises ExecutionBusy if it is running elsewhere."""
    try:
        attempt, previous = await run_in_threadpool(scenario_runs.claim_execution, user_id, request_id)
    except StorageError as error:
        logger.warning("Execution progress is not persisted yet: %s", error)
        attempt, previous = 1, {}
    now = datetime.now(timezone.utc)
    run = {**_new_run(), "events": list(previous.get("events") or []), "user_id": user_id,
           "request_id": request_id, "attempt": attempt, "status": "running", "run_id": None,
           "scenario": scenario[:200], "started_at": now, "finished_at": None,
           "persist": True, "live": True}
    _make_room()
    _runs[(user_id, request_id)] = run
    _current.set(run)
    _owned.set(run)
    run["heartbeat"] = asyncio.create_task(_heartbeat(run))
    _event(run, "run_started", "", f"Attempt {attempt}")


def close(status: str, detail: str = "", run_id: str | None = None) -> None:
    """Record how the execution opened by this request ended."""
    run = _owned.get()
    if run is None or not run.get("live"):
        return
    run["heartbeat"].cancel()
    if status != "completed":
        for node_id, entry in run["agents"].items():
            if entry["status"] == "running":
                message = redact(detail)[:300] or "The analysis stopped."
                entry.update(status="error", finished_at=_now(), error=message)
                _event(run, "failed", node_id, message)
    run.update(status=status, run_id=run_id, finished_at=datetime.now(timezone.utc), live=False)
    _event(run, f"run_{status}", "", redact(detail)[:300])


def review_published(user_id: str, run_id: str, kind: str = "review_published") -> None:
    """Record a review change (publication by default) and tell open streams."""
    event = {"type": kind, "node": "human_review", "at": _now(), "detail": "", "from": []}
    for (owner, _), run in list(_runs.items()):  # called from a worker thread
        if owner == user_id and run.get("run_id") == run_id:
            run["events"].append(event)
    try:
        scenario_runs.append_execution_event(user_id, run_id, event)
    except Exception as error:  # noqa: BLE001 - the review change has already succeeded
        logger.warning("Publication event not saved: %s", type(error).__name__)
    _notify(user_id)


def is_live(user_id: str, ref: str) -> bool:
    """True when this process is the one running the execution."""
    return bool(_runs.get((user_id, ref), {}).get("live"))


def track(user_id: str, request_id: str | None) -> None:
    """Record the current request's workflow under this user and request id."""
    if not request_id:
        return
    _make_room()
    run = _runs.setdefault((user_id, request_id), {**_new_run(), "user_id": user_id})
    _current.set(run)


def begin_local() -> None:
    """Make sure a trace is collected even when the client sent no request id."""
    if _current.get() is None:
        _current.set(_new_run())


def _event(run: dict, kind: str, node_id: str, detail: str = "", sources: list[str] | None = None) -> None:
    run["events"].append({"type": kind, "node": node_id, "at": _now(),
                          "detail": detail, "from": sources or []})
    _changed(run)


def start(node_id: str) -> None:
    run = _current.get()
    _node_id.set(node_id)
    if run is None:
        return
    depends_on = NODE_BY_ID.get(node_id, {}).get("depends_on", [])
    sources = [d for d in depends_on if run["agents"].get(d, {}).get("status") == "completed"]
    run["agents"][node_id] = {"id": node_id, "status": "running", "started_at": _now(),
                              "finished_at": None, "error": None, "retries": []}
    _event(run, "started", node_id, sources=sources)


def retry(agent_id: str, reason: str) -> None:
    run = _current.get()
    node_id = _node_id.get() or agent_id
    if run is not None and node_id in run["agents"]:
        run["agents"][node_id]["retries"].append({"reason": reason, "at": _now()})
        _event(run, "retry", node_id, reason)


def finish(node_id: str, error: str | None = None, output: str | None = None,
           timed_out: bool = False) -> None:
    run = _current.get()
    if run is not None and node_id in run["agents"]:
        error = error and redact(error)[:300]
        run["agents"][node_id].update(status="error" if error else "completed",
                                      finished_at=_now(), error=error)
        if timed_out:
            run["agents"][node_id]["timed_out"] = True
        if output:
            run["outputs"][node_id] = output[:MAX_OUTPUT]
        kind = "timed_out" if timed_out else "failed" if error else "completed"
        _event(run, kind, node_id, error or "")


def condition(node_id: str, met: bool, reason: str) -> None:
    run = _current.get()
    if run is not None:
        run["conditions"][node_id] = {"met": met, "reason": reason}
        _event(run, "branch_taken" if met else "branch_skipped", node_id, reason)


def _public(run: dict) -> dict:
    five = [n["id"] for n in NODES if n["kind"] == "agent"]
    entries = dict(run["agents"])  # copied: a worker thread may read a live run
    return {
        "agents": [dict(entries[i]) for i in entries if i in five],
        "tasks": [dict(entries[i]) for i in entries if i not in five],
        "conditions": dict(run["conditions"]),
        "events": list(run["events"]),
        "graph": NODES,
    }


def export() -> dict:
    """Trace of the current run, for saving with the result."""
    return _public(_current.get() or _new_run())


def snapshot(user_id: str, ref: str, include_outputs: bool = False) -> dict:
    """Progress by request id or run id. Falls back to MongoDB after a restart."""
    run = _runs.get((user_id, ref))
    if not (run and run.get("live")):
        try:
            stored = scenario_runs.find_execution(user_id, ref)
        except StorageError as error:
            if run is None:
                raise
            logger.warning("Stored progress unavailable: %s", error)
            stored = None
        # Memory wins only if it holds more than storage, e.g. after failed writes.
        if stored and (run is None or len(stored.get("events") or []) >= len(run["events"])):
            run = {**_new_run(), **stored}
    if run is None:
        return {"server_time": _now(), "agents": []}
    data = {"server_time": _now(), **_public(run)}
    for key in ("status", "attempt", "run_id"):
        if run.get(key) is not None:
            data[key] = run[key]
    if run.get("outputs"):
        if include_outputs:
            data["outputs"] = dict(run["outputs"])
        else:
            data["withheld"] = True
    return data
