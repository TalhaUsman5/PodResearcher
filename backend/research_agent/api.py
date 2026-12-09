"""FastAPI app. Run with:  uvicorn research_agent.api:app --reload --port 8000"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import Any, Literal

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from . import HARNESS_VERSION
from .config import Settings, get_settings
from .roles import build_roles
from .service import InvalidTransition, RunService
from .store import InMemoryRunStore, PostgresRunStore

logging.basicConfig(level=logging.INFO)


class CreateRun(BaseModel):
    question: str = Field(min_length=3, max_length=4000)
    project_id: str | None = None


class Decision(BaseModel):
    action: Literal["approve", "edit", "reject"]
    feedback: str | None = None
    plan: list[dict[str, Any]] | None = None


def build_service(settings: Settings) -> tuple[RunService, Any]:
    """Returns the service and a closeable resource (DB pool) or None."""
    if settings.database_url:
        from langgraph.checkpoint.postgres import PostgresSaver
        from psycopg_pool import ConnectionPool

        pool = ConnectionPool(settings.database_url, max_size=10,
                              kwargs={"autocommit": True, "prepare_threshold": 0}, open=True)
        checkpointer = PostgresSaver(pool)
        checkpointer.setup()
        store = PostgresRunStore(pool)
    else:
        from langgraph.checkpoint.memory import InMemorySaver

        pool, checkpointer, store = None, InMemorySaver(), InMemoryRunStore()
    return RunService(settings, store, build_roles(settings), checkpointer), pool


def create_app(service: RunService | None = None) -> FastAPI:
    settings = get_settings()
    resources: dict[str, Any] = {}

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if service is None:
            svc, pool = build_service(settings)
            resources["service"], resources["pool"] = svc, pool
        else:
            resources["service"], resources["pool"] = service, None
        yield
        if resources.get("pool") is not None:
            resources["pool"].close()

    app = FastAPI(title="Research Agent", version=HARNESS_VERSION, lifespan=lifespan)
    app.add_middleware(CORSMiddleware, allow_origins=[o.strip() for o in settings.cors_origins.split(",")],
                       allow_methods=["*"], allow_headers=["*"])

    def svc() -> RunService:
        return resources["service"]

    def get_or_404(run_id: str):
        run = svc().store.get_run(run_id)
        if run is None:
            raise HTTPException(404, "Run not found")
        return run

    @app.get("/health")
    def health():
        return {"ok": True, "version": HARNESS_VERSION, "fake_mode": settings.fake_mode,
                "database": bool(settings.database_url), "tracing": settings.tracing_enabled}

    @app.post("/runs", status_code=201)
    def create_run(body: CreateRun):
        return svc().start_run(body.question.strip(), body.project_id).to_dict()

    @app.get("/runs")
    def list_runs(limit: int = 50):
        return [r.to_dict() for r in svc().store.list_runs(limit)]

    @app.get("/runs/{run_id}")
    def get_run(run_id: str):
        return get_or_404(run_id).to_dict()

    @app.get("/runs/{run_id}/events")
    def get_events(run_id: str, after: int = 0):
        get_or_404(run_id)
        return [e.to_dict() for e in svc().store.list_events(run_id, after)]

    @app.post("/runs/{run_id}/decision")
    def decide(run_id: str, body: Decision):
        get_or_404(run_id)
        try:
            return svc().decide(run_id, body.action, body.feedback, body.plan).to_dict()
        except InvalidTransition as e:
            raise HTTPException(409, str(e))

    @app.post("/runs/{run_id}/cancel")
    def cancel(run_id: str):
        get_or_404(run_id)
        try:
            return svc().cancel(run_id).to_dict()
        except InvalidTransition as e:
            raise HTTPException(409, str(e))

    return app


app = create_app()
