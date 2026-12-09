"""Lifecycle tests in fake mode: no API keys, no database."""

import pytest
from langgraph.checkpoint.memory import InMemorySaver

from research_agent.config import Settings
from research_agent.roles import FakePlanner, FakeResearcher, FakeWriter, ResearchResult, Roles
from research_agent.service import InvalidTransition, RunService
from research_agent.store import InMemoryRunStore, RunStatus


def make_service(roles: Roles | None = None) -> RunService:
    settings = Settings(fake_mode=True, _env_file=None)
    roles = roles or Roles(FakePlanner(), FakeResearcher(), FakeWriter())
    return RunService.inline(settings, InMemoryRunStore(), roles, InMemorySaver())


def statuses(svc, run_id):
    return [e.data["status"] for e in svc.store.list_events(run_id) if e.kind == "status"]


def test_run_stops_for_approval():
    svc = make_service()
    run = svc.start_run("What is the market for solar inverters in Lagos?")
    run = svc.store.get_run(run.id)
    assert run.status == RunStatus.AWAITING_APPROVAL
    assert run.brief and len(run.plan) == 2
    assert run.report is None


def test_approve_runs_to_completion():
    svc = make_service()
    run = svc.start_run("Compare open-source vector databases")
    svc.decide(run.id, "approve")
    run = svc.store.get_run(run.id)
    assert run.status == RunStatus.COMPLETED
    assert "## Sources" in run.report
    assert statuses(svc, run.id) == [
        "submitted", "planning", "awaiting_approval", "executing",
        "analysing", "verifying", "generating_report", "completed",
    ]


def test_edit_replans_with_feedback():
    svc = make_service()
    run = svc.start_run("Question")
    svc.decide(run.id, "edit", feedback="Focus on Nigeria only")
    run = svc.store.get_run(run.id)
    assert run.status == RunStatus.AWAITING_APPROVAL
    assert any(t["objective"] == "Focus on Nigeria only" for t in run.plan)
    svc.decide(run.id, "approve")
    assert svc.store.get_run(run.id).status == RunStatus.COMPLETED


def test_approve_with_user_edited_plan():
    seen = {}

    class SpyResearcher(FakeResearcher):
        def research(self, brief, plan, config):
            seen["plan"] = plan
            return super().research(brief, plan, config)

    svc = make_service(Roles(FakePlanner(), SpyResearcher(), FakeWriter()))
    run = svc.start_run("Question")
    custom = [{"title": "Only task", "objective": "Do one thing", "kind": "web"}]
    svc.decide(run.id, "approve", plan=custom)
    assert seen["plan"] == custom
    assert svc.store.get_run(run.id).plan == custom


def test_reject_cancels():
    svc = make_service()
    run = svc.start_run("Question")
    svc.decide(run.id, "reject")
    assert svc.store.get_run(run.id).status == RunStatus.CANCELLED


def test_cancel_while_awaiting_approval():
    svc = make_service()
    run = svc.start_run("Question")
    svc.cancel(run.id)
    assert svc.store.get_run(run.id).status == RunStatus.CANCELLED
    with pytest.raises(InvalidTransition):
        svc.decide(run.id, "approve")


def test_cancel_requested_stops_before_next_state():
    class CancellingResearcher(FakeResearcher):
        def __init__(self):
            self.svc = None

        def research(self, brief, plan, config):
            # Simulate the user pressing cancel while research is running.
            run_id = config["configurable"]["thread_id"]
            self.svc.cancel(run_id)
            return super().research(brief, plan, config)

    researcher = CancellingResearcher()
    svc = make_service(Roles(FakePlanner(), researcher, FakeWriter()))
    researcher.svc = svc
    run = svc.start_run("Question")
    svc.decide(run.id, "approve")
    run = svc.store.get_run(run.id)
    assert run.status == RunStatus.CANCELLED
    assert run.report is None


def test_researcher_error_marks_run_failed():
    class Boom(FakeResearcher):
        def research(self, brief, plan, config) -> ResearchResult:
            raise RuntimeError("search API down")

    svc = make_service(Roles(FakePlanner(), Boom(), FakeWriter()))
    run = svc.start_run("Question")
    svc.decide(run.id, "approve")
    run = svc.store.get_run(run.id)
    assert run.status == RunStatus.FAILED
    assert "search API down" in run.error


def test_decide_rejects_edit_without_feedback():
    svc = make_service()
    run = svc.start_run("Question")
    with pytest.raises(InvalidTransition):
        svc.decide(run.id, "edit", feedback="  ")
