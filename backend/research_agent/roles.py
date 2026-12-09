"""The three model-backed roles the lifecycle graph calls: planner, researcher, writer.

Each has a real implementation and a fake one (FAKE_MODE=true) with the same interface,
so the lifecycle graph, API and UI can be run and tested without API keys.
"""

from __future__ import annotations

import textwrap
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

from pydantic import BaseModel, Field

from . import prompts
from .config import Settings


# ----------------------------------------------------------------- planner ---
class PlanTask(BaseModel):
    title: str = Field(description="Short task name")
    objective: str = Field(description="What this task must find out")
    kind: Literal["web", "market", "product", "literature"] = "web"


class ResearchPlan(BaseModel):
    brief: str = Field(description="Focused research brief, 120-250 words")
    plan: list[PlanTask] = Field(description="2-6 research tasks")


class Planner(Protocol):
    def plan(self, question: str, feedback: str | None, previous: ResearchPlan | None, config: dict) -> ResearchPlan: ...


class LLMPlanner:
    def __init__(self, settings: Settings):
        from .llm import get_chat_model

        self.model = get_chat_model(settings, "planner").with_structured_output(
            ResearchPlan, method="function_calling"  # widest OpenRouter model support
        )

    def plan(self, question, feedback, previous, config) -> ResearchPlan:
        user = f"Research question:\n{question}"
        if previous and feedback:
            user += (f"\n\nPrevious plan:\n{previous.model_dump_json(indent=2)}"
                     f"\n\nUser feedback on that plan (apply it):\n{feedback}")
        return self.model.invoke([("system", prompts.PLANNER), ("user", user)], config=config)


class FakePlanner:
    def plan(self, question, feedback, previous, config) -> ResearchPlan:
        tasks = [
            PlanTask(title="Background", objective=f"Establish background and key facts for: {question}", kind="web"),
            PlanTask(title="Current state", objective=f"Find recent developments relevant to: {question}", kind="market"),
        ]
        if feedback:
            tasks.append(PlanTask(title="Feedback follow-up", objective=feedback, kind="web"))
        return ResearchPlan(brief=f"[fake] Brief for: {question}", plan=tasks)


# -------------------------------------------------------------- researcher ---
@dataclass
class ResearchResult:
    findings: dict[str, str] = field(default_factory=dict)  # path -> markdown
    summary: str = ""


class Researcher(Protocol):
    def research(self, brief: str, plan: list[dict[str, Any]], config: dict) -> ResearchResult: ...


def plan_to_markdown(plan: list[dict[str, Any]]) -> str:
    return "\n".join(f"{i}. **{t['title']}** ({t.get('kind', 'web')}): {t['objective']}" for i, t in enumerate(plan, 1))


class DeepAgentsResearcher:
    """Supervisor + worker subagents built with the Deep Agents SDK."""

    def __init__(self, settings: Settings):
        from deepagents import create_deep_agent

        from .llm import get_chat_model
        from .tools import RESEARCH_TOOLS

        self.settings = settings
        worker = get_chat_model(settings, "worker")
        subagents = [
            {"name": "web-researcher", "description": "General web research for factual and background questions.",
             "system_prompt": prompts.WEB_RESEARCHER, "tools": RESEARCH_TOOLS, "model": worker},
            {"name": "market-researcher", "description": "Market size, competitors, pricing, regulation, trends.",
             "system_prompt": prompts.MARKET_RESEARCHER, "tools": RESEARCH_TOOLS, "model": worker},
            {"name": "product-researcher", "description": "Specific products, features, pricing, reviews, specs.",
             "system_prompt": prompts.PRODUCT_RESEARCHER, "tools": RESEARCH_TOOLS, "model": worker},
            {"name": "literature-researcher", "description": "Academic papers, reports and studies.",
             "system_prompt": prompts.LITERATURE_RESEARCHER, "tools": RESEARCH_TOOLS, "model": worker},
        ]
        self.agent = create_deep_agent(
            model=get_chat_model(settings, "supervisor"),
            tools=[],
            system_prompt=prompts.SUPERVISOR,
            subagents=subagents,
            name="research-supervisor",
        )

    def research(self, brief, plan, config) -> ResearchResult:
        from deepagents.backends.utils import create_file_data, file_data_to_string

        state = {
            "messages": [("user", "Carry out the approved research plan in /plan.md for the brief in /brief.md.")],
            "files": {
                "/brief.md": create_file_data(brief),
                "/plan.md": create_file_data(plan_to_markdown(plan)),
            },
        }
        cfg = {**config, "recursion_limit": self.settings.researcher_recursion_limit}
        result = self.agent.invoke(state, config=cfg)

        findings = {}
        for path, data in (result.get("files") or {}).items():
            if path.startswith("/findings/"):
                findings[path] = file_data_to_string(data) if isinstance(data, dict) else str(data)
        summary = ""
        if result.get("messages"):
            content = result["messages"][-1].content
            summary = content if isinstance(content, str) else str(content)
        if not findings and summary:
            # Supervisor forgot to save files: keep its final message as the only finding.
            findings["/findings/supervisor-summary.md"] = summary
        return ResearchResult(findings=findings, summary=summary)


class FakeResearcher:
    def research(self, brief, plan, config) -> ResearchResult:
        findings = {}
        for i, t in enumerate(plan, 1):
            slug = t["title"].lower().replace(" ", "-")
            findings[f"/findings/{slug}.md"] = textwrap.dedent(f"""\
                ## Findings
                - [fake] Finding for "{t['title']}" [S{i}]
                ## Sources
                - [S{i}] Example source {i} - https://example.com/source-{i} - supports the finding
                ## Gaps
                - Fake mode: no real research was done.""")
        return ResearchResult(findings=findings, summary="[fake] Research complete.")


# ------------------------------------------------------------------ writer ---
class Writer(Protocol):
    def write(self, question: str, brief: str, findings: dict[str, str], config: dict) -> str: ...


def findings_to_text(findings: dict[str, str], limit: int) -> str:
    text = "\n\n".join(f"### {path}\n{content}" for path, content in sorted(findings.items()))
    return text if len(text) <= limit else text[:limit] + "\n\n[findings truncated]"


class LLMWriter:
    def __init__(self, settings: Settings):
        from .llm import get_chat_model

        self.settings = settings
        self.model = get_chat_model(settings, "writer", temperature=0.3)

    def write(self, question, brief, findings, config) -> str:
        user = (f"Question:\n{question}\n\nBrief:\n{brief}\n\nFindings:\n"
                f"{findings_to_text(findings, self.settings.max_findings_chars)}")
        msg = self.model.invoke([("system", prompts.WRITER), ("user", user)], config=config)
        return msg.content if isinstance(msg.content, str) else str(msg.content)


class FakeWriter:
    def write(self, question, brief, findings, config) -> str:
        n = len(findings)
        sources = "\n".join(f"- [{i}] Example source {i} - https://example.com/source-{i}" for i in range(1, n + 1))
        return (f"# Report: {question}\n\n[fake] Summary drawn from {n} findings files [1].\n\n"
                f"## Limitations\n- Fake mode: no real research was done.\n\n## Sources\n{sources}\n")


# ---------------------------------------------------------------- factory ---
@dataclass
class Roles:
    planner: Planner
    researcher: Researcher
    writer: Writer


def build_roles(settings: Settings) -> Roles:
    if settings.fake_mode:
        return Roles(FakePlanner(), FakeResearcher(), FakeWriter())
    return Roles(LLMPlanner(settings), DeepAgentsResearcher(settings), LLMWriter(settings))
