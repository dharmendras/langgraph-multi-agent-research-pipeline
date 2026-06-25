"""
Search tool with two backends:
  1. DuckDuckGo (primary) — no API key, best for general web results
  2. Wikipedia Search API (fallback) — no API key, 100% reliable from any IP

DuckDuckGo can rate-limit server/datacenter IPs. Wikipedia never does.
"""

import json
import logging
import time
import urllib.parse
import urllib.request

logger = logging.getLogger(__name__)

_DDG_BACKENDS = ["api", "html", "lite"]
_WIKI_SEARCH_URL = "https://en.wikipedia.org/w/api.php"
_WIKI_SUMMARY_URL = "https://en.wikipedia.org/api/rest_v1/page/summary/{title}"
_HEADERS = {"User-Agent": "MultiAgentResearchBot/1.0 (research pipeline)"}


class SearchTool:
    """
    Stateless search tool.

    Primary:  DuckDuckGo via the duckduckgo_search library (three backends).
    Fallback: Wikipedia Search API — always available, no API key, reliable
              from server IPs where DuckDuckGo rate-limits.

    Results are always returned as {title, url, snippet} dicts.
    """

    def search(self, query: str, max_results: int = 5) -> list[dict]:
        """
        Search for the query and return up to max_results result dicts.

        Tries DuckDuckGo first (all three backends). If all DDG attempts fail
        or return 0 results, falls through to Wikipedia. Returns an empty list
        if both backends fail — never raises to the caller.

        Args:
            query:       The search query string.
            max_results: Maximum number of results to return.

        Returns:
            List of {title, url, snippet} dicts, possibly empty.
        """
        # ── Primary: DuckDuckGo ───────────────────────────────────────────────
        ddg_results = self._try_duckduckgo(query, max_results)
        if ddg_results:
            return ddg_results

        # ── Fallback: Wikipedia ───────────────────────────────────────────────
        logger.info("DDG returned 0 results — falling back to Wikipedia for query=%r", query)
        wiki_results = self._try_wikipedia(query, max_results)
        if wiki_results:
            return wiki_results

        logger.error("All search backends exhausted for query=%r", query)
        return []

    # ── DuckDuckGo ────────────────────────────────────────────────────────────

    def _try_duckduckgo(self, query: str, max_results: int) -> list[dict]:
        """Attempt DuckDuckGo search across all three backends."""
        for backend in _DDG_BACKENDS:
            try:
                raw = self._ddg_fetch(query, max_results, backend=backend)
                if raw:
                    logger.debug("DDG backend=%s returned %d results", backend, len(raw))
                    return self._normalise_ddg(raw)
            except Exception as exc:
                logger.debug("DDG backend=%s failed: %s", backend, exc)
                time.sleep(1)
        return []

    def _ddg_fetch(self, query: str, max_results: int, backend: str) -> list[dict]:
        """Single DDG fetch with one rate-limit retry."""
        from duckduckgo_search import DDGS
        try:
            from duckduckgo_search.exceptions import RatelimitException
            rate_exc = RatelimitException
        except ImportError:
            rate_exc = type("_Never", (Exception,), {})

        try:
            with DDGS() as ddgs:
                return list(ddgs.text(query, max_results=max_results, backend=backend))
        except rate_exc:
            time.sleep(3)
            with DDGS() as ddgs:
                return list(ddgs.text(query, max_results=max_results, backend=backend))

    @staticmethod
    def _normalise_ddg(raw: list[dict]) -> list[dict]:
        return [
            {
                "title": r.get("title", ""),
                "url": r.get("href", r.get("url", "")),
                "snippet": r.get("body", r.get("snippet", "")),
            }
            for r in raw
        ]

    # ── Wikipedia ─────────────────────────────────────────────────────────────

    def _try_wikipedia(self, query: str, max_results: int) -> list[dict]:
        """
        Search Wikipedia and return article summaries as result dicts.

        Uses two Wikipedia APIs (both free, no key):
          - /w/api.php?action=query&list=search  — find relevant article titles
          - /api/rest_v1/page/summary/{title}    — fetch article summaries
        """
        try:
            titles = self._wiki_search_titles(query, max_results)
            if not titles:
                return []

            results = []
            for title in titles[:max_results]:
                summary = self._wiki_fetch_summary(title)
                if summary:
                    results.append(summary)
            return results
        except Exception as exc:
            logger.error("Wikipedia fallback failed: %s", exc)
            return []

    def _wiki_search_titles(self, query: str, limit: int) -> list[str]:
        """Return a list of Wikipedia article titles matching the query."""
        params = urllib.parse.urlencode({
            "action": "query",
            "list": "search",
            "srsearch": query,
            "srlimit": limit,
            "format": "json",
            "utf8": 1,
        })
        url = f"{_WIKI_SEARCH_URL}?{params}"
        req = urllib.request.Request(url, headers=_HEADERS)
        with urllib.request.urlopen(req, timeout=8) as resp:
            data = json.loads(resp.read().decode())
        search_hits = data.get("query", {}).get("search", [])
        return [hit["title"] for hit in search_hits if "title" in hit]

    def _wiki_fetch_summary(self, title: str) -> dict | None:
        """Fetch a Wikipedia article summary and return a normalised result dict."""
        encoded = urllib.parse.quote(title.replace(" ", "_"))
        url = _WIKI_SUMMARY_URL.format(title=encoded)
        req = urllib.request.Request(url, headers=_HEADERS)
        try:
            with urllib.request.urlopen(req, timeout=8) as resp:
                data = json.loads(resp.read().decode())
        except Exception:
            return None

        snippet = data.get("extract", "")
        if not snippet:
            return None

        return {
            "title": data.get("title", title),
            "url": data.get("content_urls", {}).get("desktop", {}).get("page", ""),
            "snippet": snippet[:500],
        }
