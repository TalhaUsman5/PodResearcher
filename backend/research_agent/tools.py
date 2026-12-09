"""Research tools for worker subagents.

Milestone 3 adds: academic search (OpenAlex / Semantic Scholar / arXiv) and the
library MCP server's tools (search_library, get_passage), loaded via langchain-mcp-adapters.
"""

from __future__ import annotations

from functools import lru_cache

from langchain_core.tools import tool

from .config import get_settings

MAX_PAGE_CHARS = 12_000


@lru_cache
def _tavily():
    from tavily import TavilyClient

    key = get_settings().tavily_api_key
    if not key:
        raise RuntimeError("TAVILY_API_KEY is not set.")
    return TavilyClient(api_key=key)


@tool
def web_search(query: str, max_results: int = 5) -> str:
    """Search the web. Returns titles, URLs and short snippets. Use short, specific queries."""
    res = _tavily().search(query=query, max_results=min(max_results, 8), search_depth="basic")
    lines = []
    for r in res.get("results", []):
        lines.append(f"- {r.get('title', '')}\n  URL: {r.get('url', '')}\n  {r.get('content', '')[:500]}")
    return "\n".join(lines) or "No results."


@tool
def fetch_page(url: str) -> str:
    """Fetch the readable text of a web page so you can read it before citing it."""
    res = _tavily().extract(urls=[url])
    results = res.get("results", [])
    if not results:
        failed = res.get("failed_results", [])
        return f"Could not fetch {url}: {failed[0].get('error', 'unknown error') if failed else 'no content'}"
    text = results[0].get("raw_content") or ""
    if len(text) > MAX_PAGE_CHARS:
        text = text[:MAX_PAGE_CHARS] + "\n\n[truncated]"
    return text


RESEARCH_TOOLS = [web_search, fetch_page]
