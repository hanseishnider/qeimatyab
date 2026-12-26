from __future__ import annotations

import asyncio

import httpx

from ..config import Settings
from .base import SearchError, SearchHit


class DuckDuckGoProvider:
    """رایگان و بدون کلید (بسته ddgs). ممکن است rate-limit شود."""

    async def search(self, query: str, limit: int) -> list[SearchHit]:
        try:
            from ddgs import DDGS
        except ImportError as e:
            raise SearchError("بسته ddgs نصب نیست: pip install ddgs") from e

        def run():
            return list(DDGS(timeout=6).text(query, region="wt-wt", safesearch="moderate", max_results=limit))

        try:
            rows = await asyncio.to_thread(run)
        except Exception as e:
            raise SearchError(f"جستجوی DuckDuckGo ناموفق بود: {e}") from e
        return [SearchHit(r["href"], r.get("title", ""), r.get("body", "")) for r in rows if r.get("href")]


class SearxngProvider:
    """SearXNG خودمیزبان. در settings.yml باید search.formats شامل json باشد."""

    def __init__(self, base_url: str):
        self.base_url = base_url

    async def search(self, query: str, limit: int) -> list[SearchHit]:
        try:
            async with httpx.AsyncClient(timeout=15) as c:
                r = await c.get(f"{self.base_url}/search", params={"q": query, "format": "json", "language": "fa"})
                r.raise_for_status()
                rows = r.json().get("results", [])
        except (httpx.HTTPError, ValueError) as e:
            raise SearchError(f"اتصال به SearXNG ناموفق بود: {e}") from e
        return [SearchHit(x["url"], x.get("title", ""), x.get("content", "")) for x in rows[:limit] if x.get("url")]


class BraveProvider:
    def __init__(self, api_key: str):
        if not api_key:
            raise SearchError("BRAVE_API_KEY تنظیم نشده است.")
        self.api_key = api_key

    async def search(self, query: str, limit: int) -> list[SearchHit]:
        try:
            async with httpx.AsyncClient(timeout=15) as c:
                r = await c.get(
                    "https://api.search.brave.com/res/v1/web/search",
                    params={"q": query, "count": min(limit, 20)},
                    headers={"X-Subscription-Token": self.api_key, "Accept": "application/json"},
                )
                r.raise_for_status()
                rows = r.json().get("web", {}).get("results", [])
        except (httpx.HTTPError, ValueError) as e:
            raise SearchError(f"جستجوی Brave ناموفق بود: {e}") from e
        return [SearchHit(x["url"], x.get("title", ""), x.get("description", "")) for x in rows if x.get("url")]


def make_provider(s: Settings):
    if s.search_provider == "searxng":
        return SearxngProvider(s.searxng_url)
    if s.search_provider == "brave":
        return BraveProvider(s.brave_api_key)
    return DuckDuckGoProvider()
