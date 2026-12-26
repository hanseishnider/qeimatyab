from __future__ import annotations

import os
from dataclasses import dataclass


def _bool(value: str | None, default: bool) -> bool:
    if value is None or value == "":
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    search_provider: str = "ddg"
    searxng_url: str = "http://localhost:8080"
    brave_api_key: str = ""
    max_pages: int = 24
    max_per_domain: int = 2
    fetch_timeout: float = 6.0
    concurrency: int = 10
    respect_robots: bool = True
    cache_ttl: int = 900
    search_deadline: float = 25.0
    min_relevance: float = 0.6
    user_agent: str = (
        "Mozilla/5.0 (compatible; QimatyabBot/0.2; +https://qimatyab.onrender.com/bot) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
    )

    @classmethod
    def from_env(cls) -> "Settings":
        e = os.environ.get
        return cls(
            search_provider=e("SEARCH_PROVIDER", "ddg").strip().lower(),
            searxng_url=e("SEARXNG_URL", cls.searxng_url).rstrip("/"),
            brave_api_key=e("BRAVE_API_KEY", ""),
            max_pages=int(e("MAX_PAGES", cls.max_pages)),
            max_per_domain=int(e("MAX_PER_DOMAIN", cls.max_per_domain)),
            fetch_timeout=float(e("FETCH_TIMEOUT", cls.fetch_timeout)),
            concurrency=int(e("CONCURRENCY", cls.concurrency)),
            respect_robots=_bool(e("RESPECT_ROBOTS"), True),
            cache_ttl=int(e("CACHE_TTL", cls.cache_ttl)),
            search_deadline=float(e("SEARCH_DEADLINE", cls.search_deadline)),
            min_relevance=float(e("MIN_RELEVANCE", cls.min_relevance)),
            user_agent=e("USER_AGENT", cls.user_agent),
        )
