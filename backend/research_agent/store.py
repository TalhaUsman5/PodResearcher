"""Run storage: status, plan, report and an event log per research run.

Two implementations share one interface:
- InMemoryRunStore: tests and fake-mode demos without a database.
- PostgresRunStore: real use (tables created by db/init.sql).
"""

from __future__ import annotations

import json
import threading
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Protocol


class RunStatus(str, Enum):
    SUBMITTED = "submitted"
    PLANNING = "planning"
    AWAITING_APPROVAL = "awaiting_approval"
    EXECUTING = "executing"
    ANALYSING = "analysing"
    VERIFYING = "verifying"
    REVISING = "revising"
    GENERATING_REPORT = "generating_report"
    COMPLETED = "completed"
    PAUSED = "paused"
    CANCELLED = "cancelled"
    FAILED = "failed"


TERMINAL = {RunStatus.COMPLETED, RunStatus.CANCELLED, RunStatus.FAILED}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class Run:
    id: str
    question: str
    status: RunStatus = RunStatus.SUBMITTED
    project_id: str | None = None
    brief: str | None = None
    plan: list[dict[str, Any]] | None = None
    report: str | None = None
    error: str | None = None
    cancel_requested: bool = False
    created_at: str = field(default_factory=_now)
    updated_at: str = field(default_factory=_now)

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["status"] = self.status.value
        return d


@dataclass
class RunEvent:
    seq: int
    run_id: str
    kind: str  # "status" | "log" | "error"
    message: str
    data: dict[str, Any] | None = None
    created_at: str = field(default_factory=_now)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class RunStore(Protocol):
    def create_run(self, question: str, project_id: str | None = None) -> Run: ...
    def get_run(self, run_id: str) -> Run | None: ...
    def list_runs(self, limit: int = 50) -> list[Run]: ...
    def update_run(self, run_id: str, **fields: Any) -> Run: ...
    def add_event(self, run_id: str, kind: str, message: str, data: dict | None = None) -> RunEvent: ...
    def list_events(self, run_id: str, after: int = 0) -> list[RunEvent]: ...


class InMemoryRunStore:
    def __init__(self) -> None:
        self._runs: dict[str, Run] = {}
        self._events: dict[str, list[RunEvent]] = {}
        self._lock = threading.Lock()

    def create_run(self, question: str, project_id: str | None = None) -> Run:
        run = Run(id=str(uuid.uuid4()), question=question, project_id=project_id)
        with self._lock:
            self._runs[run.id] = run
            self._events[run.id] = []
        self.add_event(run.id, "status", "Run submitted", {"status": RunStatus.SUBMITTED.value})
        return run

    def get_run(self, run_id: str) -> Run | None:
        return self._runs.get(run_id)

    def list_runs(self, limit: int = 50) -> list[Run]:
        return sorted(self._runs.values(), key=lambda r: r.created_at, reverse=True)[:limit]

    def update_run(self, run_id: str, **fields: Any) -> Run:
        with self._lock:
            run = self._runs[run_id]
            for k, v in fields.items():
                if k == "status" and not isinstance(v, RunStatus):
                    v = RunStatus(v)
                setattr(run, k, v)
            run.updated_at = _now()
            return run

    def add_event(self, run_id: str, kind: str, message: str, data: dict | None = None) -> RunEvent:
        with self._lock:
            events = self._events.setdefault(run_id, [])
            ev = RunEvent(seq=len(events) + 1, run_id=run_id, kind=kind, message=message, data=data)
            events.append(ev)
            return ev

    def list_events(self, run_id: str, after: int = 0) -> list[RunEvent]:
        return [e for e in self._events.get(run_id, []) if e.seq > after]


class PostgresRunStore:
    """Postgres-backed store. Expects the schema from db/init.sql."""

    _COLS = ("id", "question", "status", "project_id", "brief", "plan", "report", "error",
             "cancel_requested", "created_at", "updated_at")

    def __init__(self, pool) -> None:  # psycopg_pool.ConnectionPool
        self.pool = pool

    def _row_to_run(self, row) -> Run:
        d = dict(zip(self._COLS, row))
        d["id"] = str(d["id"])
        d["project_id"] = str(d["project_id"]) if d["project_id"] else None
        d["status"] = RunStatus(d["status"])
        d["created_at"] = d["created_at"].isoformat()
        d["updated_at"] = d["updated_at"].isoformat()
        return Run(**d)

    def create_run(self, question: str, project_id: str | None = None) -> Run:
        with self.pool.connection() as conn:
            row = conn.execute(
                f"INSERT INTO runs (question, project_id) VALUES (%s, %s) RETURNING {', '.join(self._COLS)}",
                (question, project_id),
            ).fetchone()
        run = self._row_to_run(row)
        self.add_event(run.id, "status", "Run submitted", {"status": RunStatus.SUBMITTED.value})
        return run

    def get_run(self, run_id: str) -> Run | None:
        with self.pool.connection() as conn:
            row = conn.execute(f"SELECT {', '.join(self._COLS)} FROM runs WHERE id = %s", (run_id,)).fetchone()
        return self._row_to_run(row) if row else None

    def list_runs(self, limit: int = 50) -> list[Run]:
        with self.pool.connection() as conn:
            rows = conn.execute(
                f"SELECT {', '.join(self._COLS)} FROM runs ORDER BY created_at DESC LIMIT %s", (limit,)
            ).fetchall()
        return [self._row_to_run(r) for r in rows]

    def update_run(self, run_id: str, **fields: Any) -> Run:
        sets, vals = [], []
        for k, v in fields.items():
            if k not in self._COLS or k in ("id", "created_at", "updated_at"):
                raise ValueError(f"Unknown run field: {k}")
            if isinstance(v, RunStatus):
                v = v.value
            if k == "plan" and v is not None:
                v = json.dumps(v)
            sets.append(f"{k} = %s")
            vals.append(v)
        sets.append("updated_at = now()")
        with self.pool.connection() as conn:
            row = conn.execute(
                f"UPDATE runs SET {', '.join(sets)} WHERE id = %s RETURNING {', '.join(self._COLS)}",
                (*vals, run_id),
            ).fetchone()
        return self._row_to_run(row)

    def add_event(self, run_id: str, kind: str, message: str, data: dict | None = None) -> RunEvent:
        with self.pool.connection() as conn:
            row = conn.execute(
                """INSERT INTO run_events (run_id, seq, kind, message, data)
                   VALUES (%s, (SELECT COALESCE(MAX(seq), 0) + 1 FROM run_events WHERE run_id = %s), %s, %s, %s)
                   RETURNING seq, created_at""",
                (run_id, run_id, kind, message, json.dumps(data) if data is not None else None),
            ).fetchone()
        return RunEvent(seq=row[0], run_id=run_id, kind=kind, message=message, data=data, created_at=row[1].isoformat())

    def list_events(self, run_id: str, after: int = 0) -> list[RunEvent]:
        with self.pool.connection() as conn:
            rows = conn.execute(
                "SELECT seq, kind, message, data, created_at FROM run_events WHERE run_id = %s AND seq > %s ORDER BY seq",
                (run_id, after),
            ).fetchall()
        return [RunEvent(seq=r[0], run_id=run_id, kind=r[1], message=r[2], data=r[3], created_at=r[4].isoformat()) for r in rows]
