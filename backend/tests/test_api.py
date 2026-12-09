"""API tests in fake mode."""

from fastapi.testclient import TestClient
from langgraph.checkpoint.memory import InMemorySaver

from research_agent.api import create_app
from research_agent.config import Settings
from research_agent.roles import FakePlanner, FakeResearcher, FakeWriter, Roles
from research_agent.service import RunService
from research_agent.store import InMemoryRunStore


def client() -> TestClient:
    svc = RunService.inline(Settings(fake_mode=True, _env_file=None), InMemoryRunStore(),
                            Roles(FakePlanner(), FakeResearcher(), FakeWriter()), InMemorySaver())
    return TestClient(create_app(service=svc))


def test_full_flow_over_http():
    with client() as c:
        r = c.post("/runs", json={"question": "What drives EV adoption in Kenya?"})
        assert r.status_code == 201
        run_id = r.json()["id"]

        run = c.get(f"/runs/{run_id}").json()
        assert run["status"] == "awaiting_approval"
        assert len(run["plan"]) >= 1

        assert c.post(f"/runs/{run_id}/decision", json={"action": "approve"}).status_code == 200
        run = c.get(f"/runs/{run_id}").json()
        assert run["status"] == "completed"
        assert run["report"].startswith("# Report")

        events = c.get(f"/runs/{run_id}/events").json()
        assert events[-1]["data"]["status"] == "completed"
        later = c.get(f"/runs/{run_id}/events", params={"after": events[-2]["seq"]}).json()
        assert len(later) == 1

        assert [x["id"] for x in c.get("/runs").json()] == [run_id]


def test_conflicts_and_not_found():
    with client() as c:
        assert c.get("/runs/nope").status_code == 404
        run_id = c.post("/runs", json={"question": "Question here"}).json()["id"]
        c.post(f"/runs/{run_id}/decision", json={"action": "approve"})
        # Already completed: no more decisions or cancels.
        assert c.post(f"/runs/{run_id}/decision", json={"action": "approve"}).status_code == 409
        assert c.post(f"/runs/{run_id}/cancel").status_code == 409
        assert c.post("/runs", json={"question": "x"}).status_code == 422
