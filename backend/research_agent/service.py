"""Runs the lifecycle graph for each research run in a background thread."""

from __future__ import annotations

import logging
import traceback
from concurrent.futures import Executor, ThreadPoolExecutor
from typing import Any

from langgraph.types import Command

from .config import Settings
from .lifecycle import RunCancelled, build_lifecycle_graph
from .roles import Roles
from .store import TERMINAL, Run, RunStatus, RunStore
from .tracing import run_config

log = logging.getLogger(__name__)


class InvalidTransition(Exception):
    pass


class _InlineExecutor(Executor):
    """Runs work immediately in the caller's thread (tests)."""

    def submit(self, fn, *args, **kwargs):
        fn(*args, **kwargs)


class RunService:
    def __init__(self, settings: Settings, store: RunStore, roles: Roles, checkpointer,
                 executor: Executor | None = None):
        self.settings = settings
        self.store = store
        self.graph = build_lifecycle_graph(store, roles, checkpointer)
        self.executor = executor or ThreadPoolExecutor(max_workers=4, thread_name_prefix="run")

    @classmethod
    def inline(cls, settings, store, roles, checkpointer) -> "RunService":
        return cls(settings, store, roles, checkpointer, executor=_InlineExecutor())

    # ------------------------------------------------------------------ API --
    def start_run(self, question: str, project_id: str | None = None) -> Run:
        run = self.store.create_run(question, project_id)
        self.executor.submit(self._drive, run.id, {"run_id": run.id, "question": question})
        return self.store.get_run(run.id)

    def decide(self, run_id: str, action: str, feedback: str | None = None,
               plan: list[dict[str, Any]] | None = None) -> Run:
        run = self._require(run_id)
        if run.status != RunStatus.AWAITING_APPROVAL:
            raise InvalidTransition(f"Run is {run.status.value}, not awaiting approval")
        if action == "edit" and not (feedback or "").strip():
            raise InvalidTransition("Editing a plan needs feedback")
        resume = {"action": action, "feedback": feedback, "plan": plan}
        self.executor.submit(self._drive, run_id, Command(resume=resume))
        return self.store.get_run(run_id)

    def cancel(self, run_id: str) -> Run:
        run = self._require(run_id)
        if run.status in TERMINAL:
            raise InvalidTransition(f"Run is already {run.status.value}")
        if run.status == RunStatus.AWAITING_APPROVAL:
            # Graph is parked at the interrupt: nothing running, cancel directly.
            self.store.update_run(run_id, status=RunStatus.CANCELLED, cancel_requested=True)
            self.store.add_event(run_id, "status", "Cancelled by user", {"status": "cancelled"})
        else:
            # Takes effect when the running graph enters its next state.
            # Known limit: a research step already in progress finishes first.
            self.store.update_run(run_id, cancel_requested=True)
            self.store.add_event(run_id, "log", "Cancel requested; stopping at the next step")
        return self.store.get_run(run_id)

    # ------------------------------------------------------------ internals --
    def _require(self, run_id: str) -> Run:
        run = self.store.get_run(run_id)
        if run is None:
            raise KeyError(run_id)
        return run

    def _drive(self, run_id: str, graph_input: Any) -> None:
        config = run_config(self.settings, run_id)
        try:
            self.graph.invoke(graph_input, config=config)
        except RunCancelled:
            self.store.update_run(run_id, status=RunStatus.CANCELLED)
            self.store.add_event(run_id, "status", "Cancelled by user", {"status": "cancelled"})
        except Exception as exc:  # unrecoverable error -> failed
            log.exception("Run %s failed", run_id)
            self.store.update_run(run_id, status=RunStatus.FAILED, error=f"{type(exc).__name__}: {exc}")
            self.store.add_event(run_id, "error", f"Run failed: {type(exc).__name__}: {exc}",
                                 {"status": "failed", "traceback": traceback.format_exc()[-4000:]})
        finally:
            for cb in config.get("callbacks", []):
                client = getattr(cb, "client", None)
                if client is not None and hasattr(client, "flush"):
                    client.flush()
