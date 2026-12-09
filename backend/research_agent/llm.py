"""Chat models per role, all through OpenRouter's OpenAI-compatible API."""

from typing import Literal

from langchain_openai import ChatOpenAI

from .config import Settings

Role = Literal["planner", "supervisor", "worker", "writer"]


def model_id(settings: Settings, role: Role) -> str:
    return {
        "planner": settings.model_planner,
        "supervisor": settings.model_supervisor,
        "worker": settings.model_worker,
        "writer": settings.model_writer,
    }[role]


def get_chat_model(settings: Settings, role: Role, temperature: float = 0.2) -> ChatOpenAI:
    if not settings.openrouter_api_key:
        raise RuntimeError("OPENROUTER_API_KEY is not set (or set FAKE_MODE=true to run without keys).")
    return ChatOpenAI(
        model=model_id(settings, role),
        api_key=settings.openrouter_api_key,
        base_url=settings.openrouter_base_url,
        temperature=temperature,
        default_headers={"X-Title": "Research Agent"},
    )
