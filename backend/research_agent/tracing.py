"""Langfuse tracing. Every run is one Langfuse session, tagged with harness version and models."""

from __future__ import annotations

import os

from . import HARNESS_VERSION
from .config import Settings


def run_config(settings: Settings, run_id: str) -> dict:
    """LangGraph config for one run: thread id for checkpoints, plus Langfuse callbacks and tags."""
    config: dict = {"configurable": {"thread_id": run_id}}
    if not settings.tracing_enabled:
        return config

    os.environ.setdefault("LANGFUSE_PUBLIC_KEY", settings.langfuse_public_key)
    os.environ.setdefault("LANGFUSE_SECRET_KEY", settings.langfuse_secret_key)
    os.environ.setdefault("LANGFUSE_BASE_URL", settings.langfuse_base_url)
    from langfuse.langchain import CallbackHandler

    config["callbacks"] = [CallbackHandler()]
    config["metadata"] = {
        "langfuse_session_id": run_id,
        "langfuse_tags": [
            f"harness_version:{HARNESS_VERSION}",
            f"planner:{settings.model_planner}",
            f"supervisor:{settings.model_supervisor}",
            f"worker:{settings.model_worker}",
            f"writer:{settings.model_writer}",
        ],
        "harness_version": HARNESS_VERSION,
    }
    return config
