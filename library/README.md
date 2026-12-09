# Research library (Milestone 3)

This folder will hold the library MCP server and ingestion pipeline:

- `server.py`: FastMCP server with tools `search_library(query, k)` (hybrid: Postgres full-text +
  pgvector), `get_passage(chunk_id)`, `ingest_url(url)`, `ingest_file(path)`.
- `ingest/`: fetch, parse (Docling or PyMuPDF for PDF/DOCX), chunk, embed (OpenRouter
  embeddings), store into `documents` / `chunks` (see `db/init.sql`).
- Storage rule: open-access documents stored in full; paywalled ones as metadata + abstract/intro
  (`documents.access = 'paywalled'`).

Both the agent (via langchain-mcp-adapters) and the Next.js library page use this server.

**Thin-slice port:** the earlier research-workspace thin slice (searchable PDF/abstract library
and multi-link PDF ingestion) is the starting point for `ingest/` and the UI library page.
