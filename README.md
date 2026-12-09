# Research Agent

Ask a question, approve the research plan, get a cited report.

- **Orchestration:** LangGraph lifecycle graph (plan approval, cancel, checkpoints)
- **Research:** Deep Agents supervisor + web / market / product / literature subagents
- **Models:** OpenRouter, one model per role
- **Search:** Tavily
- **Data:** PostgreSQL + pgvector
- **Tracing:** Langfuse Cloud
- **UI:** Next.js + FastAPI

See `docs/ARCHITECTURE.md` and `docs/ROADMAP.md`. Status: Milestone 1 complete.

## Quick start

Prerequisites: Python 3.11+, Node 20+, Docker Desktop.

```bash
cp .env.example .env            # fill in OPENROUTER_API_KEY, TAVILY_API_KEY, Langfuse keys
docker compose up -d            # Postgres + pgvector

cd backend
python -m venv .venv
source .venv/bin/activate       # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -e ".[dev]"
pytest                          # runs in fake mode, no keys needed
uvicorn research_agent.api:app --reload --port 8000

# new terminal
cd frontend
cp .env.local.example .env.local
npm install
npm run dev                     # http://localhost:3000
```

**No keys yet?** Set `FAKE_MODE=true` (and optionally leave `DATABASE_URL` empty for in-memory
storage) to click through the whole flow with canned output.

## Costs to expect
Tooling is free (open source, Langfuse and Tavily free tiers). Model calls through OpenRouter
are pay-per-token; set a credit limit on your OpenRouter key while testing.
