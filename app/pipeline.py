"""جریان اصلی: کشف صفحات ← دریافت هم‌زمان ← استخراج ← فیلتر ارتباط ← استریم نتایج."""
from __future__ import annotations

import asyncio
import logging
from collections import Counter
from dataclasses import asdict, replace
from itertools import zip_longest
from typing import AsyncIterator
from urllib.parse import urlparse

from .cache import MISS, TTLCache
from .config import Settings
from .extractors import extract_offer
from .fetcher import Fetcher, FetchError
from .normalize import relevance
from .search import SearchError, SearchHit, SearchProvider

log = logging.getLogger("qimatyab")

# شبکه‌های اجتماعی، ویکی، ویدیو، آگهی و سایت‌های مقایسه‌ی قیمت (فروشگاه نیستند)
BLOCKED_DOMAINS = (
    "wikipedia.org", "youtube.com", "aparat.com", "instagram.com", "facebook.com",
    "twitter.com", "x.com", "linkedin.com", "pinterest.com", "t.me", "telegram.org",
    "reddit.com", "torob.com", "emalls.ir", "divar.ir", "sheypoor.com", "digikala.com/mag",
)


def _blocked(url: str) -> bool:
    p = urlparse(url)
    host = (p.hostname or "").lower()
    full = host.removeprefix("www.") + p.path
    return any(host == d or host.endswith("." + d) or full.startswith(d) for d in BLOCKED_DOMAINS)


async def _discover_once(queries: list[str], provider: SearchProvider, s: Settings):
    results = await asyncio.gather(*(provider.search(q, 15) for q in queries), return_exceptions=True)
    ok = [r for r in results if not isinstance(r, Exception)]
    if not ok:
        err = next(r for r in results if isinstance(r, Exception))
        raise err if isinstance(err, SearchError) else SearchError(str(err))

    hits: list[SearchHit] = []
    seen: set[str] = set()
    per_domain: Counter[str] = Counter()
    for group in zip_longest(*ok):
        for hit in group:
            if hit is None or _blocked(hit.url):
                continue
            p = urlparse(hit.url)
            key = (p.hostname or "") + p.path.rstrip("/")
            domain = (p.hostname or "").removeprefix("www.")
            if key in seen or per_domain[domain] >= s.max_per_domain:
                continue
            seen.add(key)
            per_domain[domain] += 1
            hits.append(hit)
            if len(hits) >= s.max_pages:
                return hits
    return hits


async def discover(query: str, provider: SearchProvider, s: Settings) -> list[SearchHit]:
    # اگر عبارت اول نتیجه نداد، با عبارت‌های ساده‌تر دوباره تلاش می‌کنیم
    attempts = [
        [f"{query} خرید", f"{query} خرید اقساطی"],
        [f"{query} قیمت", query],
    ]
    last_error: SearchError | None = None
    for queries in attempts:
        try:
            hits = await _discover_once(queries, provider, s)
        except SearchError as e:
            last_error = e
            continue
        if hits:
            return hits
    if last_error:
        raise last_error
    return []


async def _process(hit: SearchHit, query: str, s: Settings, fetcher: Fetcher, cache: TTLCache):
    """(offer | None, reason, url)"""
    try:
        offer = cache.get(hit.url)
        if offer is MISS:
            page = await fetcher.fetch(hit.url)
            offer = await asyncio.to_thread(extract_offer, page.html, page.url, hit.title)
            cache.set(hit.url, offer)
        if offer is None:
            return None, "no_price", hit.url
        rel = relevance(query, f"{offer.title} {hit.title}")
        if rel < s.min_relevance:
            return None, "irrelevant", hit.url
        return replace(offer, relevance=round(rel, 2)), "ok", hit.url
    except FetchError as e:
        return None, e.reason, hit.url
    except Exception:
        log.exception("processing failed: %s", hit.url)
        return None, "error", hit.url


async def search_stream(
    query: str, s: Settings, provider: SearchProvider, fetcher: Fetcher, cache: TTLCache
) -> AsyncIterator[dict]:
    yield {"type": "status", "stage": "discover", "message": "در حال پیدا کردن فروشگاه‌ها…"}
    try:
        hits = await discover(query, provider, s)
    except SearchError as e:
        yield {"type": "error", "message": str(e)}
        return

    log.info("search q=%r hits=%d", query, len(hits))
    stats: Counter[str] = Counter()
    failed: list[dict] = []
    if not hits:
        yield {"type": "done", "found": 0, "checked": 0, "stats": {}, "failed": [], "no_search_results": True}
        return

    total = len(hits)
    yield {"type": "status", "stage": "fetch", "total": total, "message": f"در حال بررسی {total} صفحه…"}
    tasks = [asyncio.create_task(_process(h, query, s, fetcher, cache)) for h in hits]
    done = found = 0
    try:
        for fut in asyncio.as_completed(tasks):
            offer, reason, url = await fut
            done += 1
            stats[reason] += 1
            log.info("page reason=%s url=%s", reason, url)
            if offer is None:
                u = urlparse(url)
                failed.append({"domain": (u.hostname or "").removeprefix("www."), "reason": reason, "path": u.path[:60]})
            if offer is not None:
                found += 1
                yield {"type": "result", "offer": asdict(offer)}
            yield {"type": "progress", "done": done, "total": total, "found": found}
    finally:
        for t in tasks:
            t.cancel()
    yield {"type": "done", "found": found, "checked": total, "stats": dict(stats), "failed": failed}
