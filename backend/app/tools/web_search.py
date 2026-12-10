"""Modular free web search utility for current events, live lookups, and cited answers."""

from dataclasses import dataclass
import html
import re
from typing import Any
from urllib.parse import quote_plus
import httpx


@dataclass
class WebSearchResult:
    title: str
    url: str
    snippet: str


async def search_web_sources(query: str, limit: int = 5) -> dict[str, Any]:
    """Search the web via DuckDuckGo Lite / Instant Answer API with graceful offline handling."""
    cleaned = query.strip()
    if not cleaned:
        return {"ok": False, "results": [], "error": "Empty search query."}

    results: list[WebSearchResult] = []
    errors: list[str] = []

    headers = {
        "User-Agent": "ECHO-Assistant/1.0 (+https://github.com/adithyasenthilkumar57-tech/chatbot)"
    }

    # 1. DuckDuckGo HTML Lite (rich current web snippets + real links, zero API keys)
    try:
        async with httpx.AsyncClient(timeout=8.0, follow_redirects=True) as client:
            resp = await client.get(
                f"https://html.duckduckgo.com/html/?q={quote_plus(cleaned)}",
                headers=headers,
            )
            if resp.status_code == 200:
                anchors = re.findall(
                    r'<a[^>]*class="result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>',
                    resp.text,
                    flags=re.S | re.I,
                )
                snippets = re.findall(
                    r'<a[^>]*class="result__snippet"[^>]*>(.*?)</a>|<div[^>]*class="result__snippet"[^>]*>(.*?)</div>',
                    resp.text,
                    flags=re.S | re.I,
                )
                for idx, (href, raw_title) in enumerate(anchors[:limit]):
                    title = html.unescape(re.sub(r"<[^>]+>", "", raw_title)).strip()
                    snip_raw = ""
                    if idx < len(snippets):
                        snip_raw = snippets[idx][0] or snippets[idx][1] or ""
                    snippet = html.unescape(re.sub(r"<[^>]+>", "", snip_raw)).strip()
                    if href and title:
                        results.append(WebSearchResult(title=title, url=href, snippet=snippet))
    except Exception as exc:
        errors.append(f"Web HTML search unavailable: {type(exc).__name__}")

    # 2. Wikipedia OpenSearch JSON API fallback when DDG returns empty
    if not results:
        try:
            async with httpx.AsyncClient(timeout=6.0) as client:
                w = await client.get(
                    "https://en.wikipedia.org/w/api.php",
                    params={
                        "action": "opensearch",
                        "search": cleaned,
                        "limit": limit,
                        "namespace": 0,
                        "format": "json",
                    },
                    headers=headers,
                )
                if w.status_code == 200:
                    payload = w.json()
                    titles = payload[1] if len(payload) > 1 else []
                    descs = payload[2] if len(payload) > 2 else []
                    urls = payload[3] if len(payload) > 3 else []
                    for t, d, u in zip(titles, descs, urls):
                        results.append(
                            WebSearchResult(
                                title=str(t),
                                url=str(u),
                                snippet=str(d) or "Wikipedia article reference",
                            )
                        )
        except Exception as exc:
            errors.append(f"Reference lookup failed: {type(exc).__name__}")

    return {
        "ok": len(results) > 0,
        "query": cleaned,
        "results": [
            {"title": r.title, "url": r.url, "snippet": r.snippet}
            for r in results[:limit]
        ],
        "error": "; ".join(errors) if not results and errors else None,
    }
