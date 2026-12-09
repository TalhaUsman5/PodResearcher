"""Outer LangGraph graph: moves one research run through its lifecycle states.

    submitted -> planning -> awaiting_approval --approve--> executing -> analysing
              -> verifying -> generating_report -> completed
    awaiting_approval --edit--> planning      (plan revised with the user's feedback)
    awaiting_approval --reject--> cancelled
    any active state --cancel requested--> cancelled;  unrecoverable error -> failed

Milestone status: `analysing` (evidence-gap loop back to executing) and `verifying`
(citation checker, revising loop) are pass-through placeholders for now. See docs/ROADMAP.md.
"""

from __future__ import annotations

from typing import Any, Literal, TypedDict

from langchain_core.runnables import RunnableConfig
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from .roles import ResearchPlan, Roles
from .store import RunStatus, RunStore


class RunCancelled(Exception):
    pass


class LifecycleState(TypedDict, total=False):
    run_id: str
    question: str
    feedback: str | None
    brief: str
    plan: list[dict[str, Any]]
    decision: Literal["approve", "edit", "reject"]
    findings: dict[str, str]
    research_summary: str
    report: str


def build_lifecycle_graph(store: RunStore, roles: Roles, checkpointer=None):
    def enter(state: LifecycleState, status: RunStatus, message: str) -> None:
        run = store.get_run(state["run_id"])
        if run is not None and run.cancel_requested:
            raise RunCancelled()
        store.update_run(state["run_id"], status=status)
        store.add_event(state["run_id"], "status", message, {"status": status.value})

    def planning(state: LifecycleState, config: RunnableConfig) -> LifecycleState:
        enter(state, RunStatus.PLANNING, "Planning: writing the brief and research plan")
        previous = None
        if state.get("plan"):
            previous = ResearchPlan(brief=state.get("brief", ""), plan=state["plan"])
        result = roles.planner.plan(state["question"], state.get("feedback"), previous, config)
        plan = [t.model_dump() for t in result.plan]
        store.update_run(state["run_id"], brief=result.brief, plan=plan, status=RunStatus.AWAITING_APPROVAL)
        store.add_event(state["run_id"], "status", "Plan ready: waiting for approval",
                        {"status": RunStatus.AWAITING_APPROVAL.value, "tasks": len(plan)})
        return {"brief": result.brief, "plan": plan, "feedback": None}

    def awaiting_approval(state: LifecycleState) -> LifecycleState:
        # Pauses the graph; resumed with Command(resume={"action": ..., "feedback": ..., "plan": ...}).
        decision = interrupt({"brief": state["brief"], "plan": state["plan"]})
        action = decision.get("action")
        if action not in ("approve", "edit", "reject"):
            raise ValueError(f"Unknown decision: {action!r}")
        update: LifecycleState = {"decision": action}
        if action == "approve" and decision.get("plan"):
            update["plan"] = decision["plan"]  # user edited tasks directly
            store.update_run(state["run_id"], plan=decision["plan"])
        if action == "edit":
            update["feedback"] = decision.get("feedback") or ""
            store.add_event(state["run_id"], "log", "Plan sent back with feedback", {"feedback": update["feedback"]})
        if action == "reject":
            store.update_run(state["run_id"], status=RunStatus.CANCELLED)
            store.add_event(state["run_id"], "status", "Plan rejected: run cancelled", {"status": "cancelled"})
        return update

    def route_after_approval(state: LifecycleState) -> str:
        return {"approve": "executing", "edit": "planning", "reject": END}[state["decision"]]

    def executing(state: LifecycleState, config: RunnableConfig) -> LifecycleState:
        enter(state, RunStatus.EXECUTING, "Executing: research team at work")
        result = roles.researcher.research(state["brief"], state["plan"], config)
        store.add_event(state["run_id"], "log", f"Research returned {len(result.findings)} findings files",
                        {"files": sorted(result.findings)})
        return {"findings": result.findings, "research_summary": result.summary}

    def analysing(state: LifecycleState) -> LifecycleState:
        # TODO(milestone 2): judge evidence sufficiency; on gaps, loop back to executing with follow-up tasks.
        enter(state, RunStatus.ANALYSING, "Analysing: checking evidence against the brief")
        return {}

    def verifying(state: LifecycleState) -> LifecycleState:
        # TODO(milestone 3): citation checker; unsupported claims -> revising -> analysing.
        enter(state, RunStatus.VERIFYING, "Verifying: citation checks (not yet implemented)")
        return {}

    def generating_report(state: LifecycleState, config: RunnableConfig) -> LifecycleState:
        enter(state, RunStatus.GENERATING_REPORT, "Writing the report")
        report = roles.writer.write(state["question"], state["brief"], state.get("findings", {}), config)
        store.update_run(state["run_id"], report=report, status=RunStatus.COMPLETED)
        store.add_event(state["run_id"], "status", "Completed", {"status": RunStatus.COMPLETED.value})
        return {"report": report}

    g = StateGraph(LifecycleState)
    g.add_node("planning", planning)
    g.add_node("awaiting_approval", awaiting_approval)
    g.add_node("executing", executing)
    g.add_node("analysing", analysing)
    g.add_node("verifying", verifying)
    g.add_node("generating_report", generating_report)
    g.add_edge(START, "planning")
    g.add_edge("planning", "awaiting_approval")
    g.add_conditional_edges("awaiting_approval", route_after_approval, ["executing", "planning", END])
    g.add_edge("executing", "analysing")
    g.add_edge("analysing", "verifying")
    g.add_edge("verifying", "generating_report")
    g.add_edge("generating_report", END)
    return g.compile(checkpointer=checkpointer)
