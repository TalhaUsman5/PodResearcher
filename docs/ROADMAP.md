# Roadmap

## Version 1: research agent (current)
Success: a user submits a question, gets a well-sourced report, inspects the supporting evidence,
and can continue the project later. Excludes code execution, ML training, statistical
experiments and multi-tenant SaaS (Versions 2 and 3).

### Milestone 1: plumbing (done in this repo)
- [x] Repo, Postgres + pgvector via Docker Compose, schema incl. library tables
- [x] LangGraph lifecycle graph with plan approval interrupt (approve / edit with feedback / reject)
- [x] Cancel and failure handling; Postgres checkpointer
- [x] Deep Agents supervisor + 4 worker subagents (web, market, product, literature) with Tavily
- [x] Single writer; OpenRouter per-role models; Langfuse tracing tagged by harness version
- [x] FastAPI + Next.js UI: submit, review/edit/approve plan, live activity, report
- [x] Fake mode + tests

### Milestone 2: scope and evidence loop
- [ ] Port useful thin-slice pieces
- [ ] `analysing`: LLM judge of evidence vs brief; on gaps, loop back to `executing` with
      targeted follow-up tasks (cap the loops); stop when supported or limits are clear
- [ ] Clarifying questions before planning (optional step in `planning`)
- [ ] Projects in the UI: group runs, continue a project with earlier reports as context
- [ ] Pause/resume (checkpoint-based) and per-state cancel inside the research step
- [ ] Stream finer-grained research progress (subagent started/finished, searches) to events

### Milestone 3: library, write and verify
- [ ] Library MCP server (FastMCP): ingest URL/PDF/DOCX, parse (Docling or PyMuPDF), chunk,
      embed (OpenRouter embeddings), hybrid search (tsvector + pgvector), get_passage
- [ ] Academic discovery tools: OpenAlex, Semantic Scholar, arXiv
- [ ] Workers search the library first, web for gaps; cited web sources get ingested
- [ ] Citation checker in `verifying`: each claim vs stored passage; URL checks;
      paywalled docs support only abstract-level claims; unsupported -> `revising`
- [ ] Library page in the UI: search, view documents and passages, upload/ingest

### Milestone 4: evaluate
- [ ] ~20-question eval set as a Langfuse dataset
- [ ] Judges: report quality, completeness, source quality; citation support rate as a score
- [ ] Compare worker models and costs per harness version

## Version 2: computational research (later)
Dataset ingestion and profiling, statistics, sandboxed Python, reproducible experiments, ML workflows.

## Version 3: research platform (later)
Research engine for hosted platform ORYXHA; multi-user team workspaces; permissions; scalable
storage and deployment; usage management.
