"""جریان اصلی: کشف صفحات ← فیلتر ← دریافت هم‌زمان ← استخراج ← استریم نتایج."""
from __future__ import annotations

import asyncio
import logging
import time
from collections import Counter
from dataclasses import asdict, replace
from itertools import zip_longest
from typing import AsyncIterator
from urllib.parse import unquote, urlparse

from .cache import MISS, TTLCache
from .config import Settings
from .extractors import diagnose, extract_offer
from .fetcher import Fetcher, FetchError
from .normalize import query_variants, relevance
from .search import SearchError, SearchHit, SearchProvider
from .urls import url_kind

log = logging.getLogger("qimatyab")

# شبکه‌های اجتماعی، ویکی، ویدیو، آگهی و سایت‌های مقایسه‌ی قیمت (فروشگاه نیستند)
BLOCKED_DOMAINS = (
    "wikipedia.org", "youtube.com", "aparat.com", "instagram.com", "facebook.com",
    "twitter.com", "x.com", "linkedin.com", "pinterest.com", "t.me", "telegram.org",
    "apple.com", "reddit.com", "torob.com", "emalls.ir", "divar.ir", "sheypoor.com", "microsoft.com",
)
PREFILTER_MIN = 0.34  # کمترین ارتباط عنوان/خلاصه‌ی نتیجه‌ی جستجو با عبارت کاربر، پیش از دریافت صفحه
SITE_QUERY_DOMAINS = ("digikala.com", "technolife.com")


def _blocked(url: str) -> bool:
    p = urlparse(url)
    host = (p.hostname or "").lower()
    return any(host == d or host.endswith("." + d) for d in BLOCKED_DOMAINS)


def build_queries(query: str) -> list[str]:
    v = query_variants(query)
    queries = [f"{v[0]} خرید"]
    if len(v) > 1:
        queries.append(f"{v[1]} خرید")
    queries += [f"{v[0]} site:{d}" for d in SITE_QUERY_DOMAINS]
    queries.append(f"{v[0]} قیمت")
    return queries


async def _discover_once(queries: list[str], query: str, provider: SearchProvider, s: Settings):
    gate = asyncio.Semaphore(3)

    async def run(q: str):
        async with gate:
            return await provider.search(q, 15)

    results = await asyncio.gather(*(run(q) for q in queries), return_exceptions=True)
    ok = [r for r in results if not isinstance(r, Exception)]
    log.info("discover queries=%d ok=%d raw=%s", len(queries), len(ok), [len(r) for r in ok])
    if not ok:
        err = next(r for r in results if isinstance(r, Exception))
        raise err if isinstance(err, SearchError) else SearchError(str(err))

    skipped: Counter[str] = Counter()
    hits: list[SearchHit] = []
    seen: set[str] = set()
    per_domain: Counter[str] = Counter()
    for group in zip_longest(*ok):
        for hit in group:
            if hit is None:
                continue
            if _blocked(hit.url):
                skipped["skipped_other"] += 1
                continue
            if url_kind(hit.url) == "listing":
                skipped["skipped_listing"] += 1
                continue
            if relevance(query, f"{hit.title} {hit.snippet} {unquote(urlparse(hit.url).path)}") < PREFILTER_MIN:
                skipped["skipped_unrelated"] += 1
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
                return hits, skipped
    return hits, skipped


async def discover(query: str, provider: SearchProvider, s: Settings):
    last_error: SearchError | None = None
    skipped: Counter[str] = Counter()
    v = query_variants(query)
    for queries in (build_queries(query), [query, f"{v[-1]} price"]):
        try:
            hits, sk = await _discover_once(queries, query, provider, s)
        except SearchError as e:
            last_error = e
            continue
        skipped.update(sk)
        if hits:
            return hits, skipped
    if last_error and not skipped:
        raise last_error
    return [], skipped


async def _process(hit: SearchHit, query: str, s: Settings, fetcher: Fetcher, cache: TTLCache):
    """(offer | None, reason, url)"""
    try:
        offer = cache.get(hit.url)
        if offer is MISS:
            page = await fetcher.fetch(hit.url)
            offer = await asyncio.to_thread(extract_offer, page.html, page.url, hit.title, url_kind(hit.url))
            cache.set(hit.url, offer)
            if offer is None:
                log.info("nodiag url=%s diag=%s", hit.url, await asyncio.to_thread(diagnose, page.html))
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
    started = time.monotonic()
    yield {"type": "status", "stage": "discover", "message": "در حال پیدا کردن فروشگاه‌ها…"}
    try:
        hits, skipped = await discover(query, provider, s)
    except SearchError as e:
        yield {"type": "error", "message": str(e)}
        return

    stats: Counter[str] = Counter(skipped)
    failed: list[dict] = []
    log.info("search q=%r hits=%d skipped=%s", query, len(hits), dict(skipped))
    if not hits:
        yield {"type": "done", "found": 0, "checked": 0, "stats": dict(stats), "failed": [], "no_search_results": True}
        return

    total = len(hits)
    yield {"type": "status", "stage": "fetch", "total": total, "message": f"در حال خواندن {total} صفحه محصول…"}
    pending = {asyncio.create_task(_process(h, query, s, fetcher, cache)) for h in hits}
    done = found = 0
    deadline = started + s.search_deadline
    try:
        while pending:
            timeout = deadline - time.monotonic()
            if timeout <= 0:
                break
            finished, pending = await asyncio.wait(pending, timeout=timeout, return_when=asyncio.FIRST_COMPLETED)
            for fut in finished:
                offer, reason, url = fut.result()
                done += 1
                stats[reason] += 1
                log.info("page reason=%s url=%s", reason, url)
                if offer is None:
                    u = urlparse(url)
                    failed.append({"domain": (u.hostname or "").removeprefix("www."), "reason": reason,
                                   "path": unquote(u.path)[:60]})
                else:
                    found += 1
                    yield {"type": "result", "offer": asdict(offer)}
                yield {"type": "progress", "done": done, "total": total, "found": found}
    finally:
        for t in pending:
            t.cancel()
    if pending:
        stats["timeout_total"] += len(pending)
    log.info("done q=%r found=%d checked=%d secs=%.1f", query, found, total, time.monotonic() - started)
    yield {"type": "done", "found": found, "checked": total, "stats": dict(stats), "failed": failed}
