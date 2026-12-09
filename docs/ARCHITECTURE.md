# Architecture

## Layers
| Layer | What | Where |
|---|---|---|
| User experience | Next.js UI: submit question, approve plan, progress, report, library | `frontend/` |
| API | FastAPI: runs, decisions, cancel, events | `backend/research_agent/api.py` |
| Orchestration | LangGraph lifecycle graph (states, interrupts, checkpoints) | `lifecycle.py`, `service.py` |
| Research | Deep Agents supervisor + worker subagents | `roles.py`, `prompts.py`, `tools.py` |
| Models | OpenRouter, one model per role | `llm.py`, `.env` |
| Foundation | PostgreSQL + pgvector, file storage, Langfuse Cloud | `db/init.sql`, `store.py`, `tracing.py` |

## Run lifecycle
```
submitted -> planning -> awaiting_approval -> executing -> analysing -> verifying -> generating_report -> completed
                ^               |  |                ^           |            |
                +--- edit ------+  |                +-- gap ----+ (M2)       +--> revising -> analysing (M3)
                                   +-- reject --> cancelled
any active state: cancel -> cancelled | unrecoverable error -> failed | pause <-> resume (M2)
```
The graph's thread id is the run id, so checkpoints, Langfuse sessions and DB rows line up.

## Model roles
| Role | Default (change in .env) | Why |
|---|---|---|
| Planner (brief + plan) | Claude Sonnet via OpenRouter | judgment |
| Supervisor | Claude Sonnet | delegation and gap-spotting |
| Workers | DeepSeek (cheap, decent at search) | most tokens are spent here |
| Writer | Claude Sonnet | report quality |
| Citation checker (M3) | strong model + code checks | accuracy |

## Research team (inside `executing`)
The supervisor reads `/brief.md` and `/plan.md` from the Deep Agents virtual filesystem,
delegates each task to a subagent (web, market, product, literature), saves each report to
`/findings/*.md`, may send one follow-up round, then stops. The writer gets only the brief and
the findings files. This follows the lessons from Anthropic's and LangChain's research agents:
parallel research, context kept in files, and a single writing pass.

## Data
- `runs`, `run_events`, `projects`: run state and activity log
- LangGraph checkpoint tables (created by `PostgresSaver.setup()`)
- `documents`, `chunks` (tsvector + vector(1536)): research library for Milestone 3

## Tracing
Each run is a Langfuse session (`langfuse_session_id = run id`), tagged with
`harness_version` and the model per role, so runs can be compared across versions on an eval set.
