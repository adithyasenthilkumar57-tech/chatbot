"""Browser control, Google search, webpage extraction, and Playwright automation."""

from __future__ import annotations

from html.parser import HTMLParser
import re
from typing import Any
from urllib.parse import quote_plus, urlparse
import webbrowser

import httpx


def _validate_http_url(url: str) -> str:
    cleaned = url.strip()
    if not cleaned:
        raise ValueError("URL cannot be empty.")
    if not cleaned.startswith(("http://", "https://")):
        cleaned = f"https://{cleaned}"
    parsed = urlparse(cleaned)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc or not parsed.hostname:
        raise ValueError(f"Unsafe or malformed URL: {url}")
    return cleaned


def _validate_public_inspect_url(url: str) -> str:
    import ipaddress
    import socket

    cleaned = _validate_http_url(url)
    host = (urlparse(cleaned).hostname or "").strip().lower()
    if host in {"localhost", "127.0.0.1", "0.0.0.0", "::1", "169.254.169.254"}:
        raise ValueError("Private or cloud-metadata addresses cannot be inspected.")
    try:
        ip_obj = ipaddress.ip_address(host)
        if ip_obj.is_private or ip_obj.is_loopback or ip_obj.is_link_local or ip_obj.is_reserved:
            raise ValueError("Private/internal IP addresses cannot be inspected.")
    except ValueError as exc:
        if "Private" in str(exc):
            raise
        try:
            for info in socket.getaddrinfo(host, None):
                resolved = ipaddress.ip_address(info[4][0].split("%")[0])
                if resolved.is_private or resolved.is_loopback or resolved.is_link_local or resolved.is_reserved:
                    raise ValueError("Resolved target points to a private/internal network.")
        except socket.gaierror:
            pass
    return cleaned


class _SimpleHTMLParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self._in_skip = False
        self._in_title = False
        self.title_parts: list[str] = []
        self.text_parts: list[str] = []
        self.links: list[dict[str, str]] = []
        self._current_href: str | None = None
        self._current_link_text: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        if t in {"script", "style", "noscript"}:
            self._in_skip = True
        elif t == "title":
            self._in_title = True
        elif t == "a":
            attr_dict = dict(attrs)
            href = attr_dict.get("href")
            if href and href.startswith(("http://", "https://")):
                self._current_href = href
                self._current_link_text = []

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in {"script", "style", "noscript"}:
            self._in_skip = False
        elif t == "title":
            self._in_title = False
        elif t == "a" and self._current_href:
            label = re.sub(r"\s+", " ", "".join(self._current_link_text)).strip()
            if label and len(self.links) < 25:
                self.links.append({"label": label[:100], "url": self._current_href})
            self._current_href = None
            self._current_link_text = []

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.title_parts.append(data)
        if not self._in_skip:
            cleaned = re.sub(r"\s+", " ", data).strip()
            if cleaned:
                self.text_parts.append(cleaned)
        if self._current_href:
            self._current_link_text.append(data)


def open_website(url: str) -> dict[str, Any]:
    validated = _validate_public_inspect_url(url)
    parsed = urlparse(validated)
    if parsed.scheme != "https":
        raise ValueError("Blocked non-HTTPS URL: only https:// websites are opened by ECHO.")
    launched = webbrowser.open(validated, new=2)
    return {"ok": bool(launched), "verified": bool(launched), "url": validated}


def search_google(query: str, open_in_browser: bool = True) -> dict[str, Any]:
    cleaned = query.strip()
    if not cleaned:
        raise ValueError("Search query cannot be empty.")
    target_url = f"https://www.google.com/search?q={quote_plus(cleaned)}"
    opened = webbrowser.open(target_url, new=2) if open_in_browser else False
    return {
        "ok": True,
        "verified": opened or not open_in_browser,
        "query": cleaned,
        "search_url": target_url,
        "opened_in_browser": bool(opened),
    }


def inspect_webpage(url: str, max_chars: int = 8000) -> dict[str, Any]:
    validated = _validate_public_inspect_url(url)
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) ECHO-DesktopAgent/1.0"}
    with httpx.Client(timeout=12.0, follow_redirects=False, headers=headers) as client:
        current = validated
        resp = None
        for _ in range(4):
            current = _validate_public_inspect_url(current)
            resp = client.get(current)
            if resp.status_code in {301, 302, 303, 307, 308} and resp.headers.get("location"):
                from urllib.parse import urljoin

                current = urljoin(current, resp.headers["location"])
                continue
            break
        assert resp is not None
    resp.raise_for_status()
    parser = _SimpleHTMLParser()
    parser.feed(resp.text)
    title = "".join(parser.title_parts).strip()
    body = " ".join(parser.text_parts)
    return {
        "ok": True,
        "verified": True,
        "url": str(resp.url),
        "status_code": resp.status_code,
        "title": title,
        "excerpt": body[:max_chars],
        "links": parser.links,
    }


def run_browser_workflow(url: str, steps: list[dict[str, Any]], headless: bool = False) -> dict[str, Any]:
    validated = _validate_http_url(url)
    try:
        from playwright.sync_api import sync_playwright  # type: ignore
    except ImportError:
        return {
            "ok": False,
            "verified": False,
            "error": "Playwright is not installed in desktop-agent/. Run scripts/setup-windows.ps1 or 'pip install playwright && playwright install chromium'.",
        }

    step_results: list[dict[str, Any]] = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=headless)
        page = browser.new_page()
        page.goto(validated, wait_until="domcontentloaded", timeout=20000)
        for idx, step in enumerate(steps[:20], start=1):
            kind = str(step.get("action") or "").lower()
            selector = str(step.get("selector") or "")
            value = str(step.get("value") or "")
            if kind == "click" and selector:
                page.click(selector, timeout=8000)
            elif kind == "fill" and selector:
                page.fill(selector, value, timeout=8000)
            elif kind == "press" and selector:
                page.press(selector, value or "Enter", timeout=8000)
            elif kind == "wait_ms":
                page.wait_for_timeout(min(max(100, int(step.get("ms") or 500)), 5000))
            step_results.append({"step": idx, "action": kind, "selector": selector, "status": "done"})
        final_title = page.title()
        final_url = page.url
        browser.close()

    return {
        "ok": True,
        "verified": True,
        "final_url": final_url,
        "final_title": final_title,
        "steps_completed": step_results,
    }
