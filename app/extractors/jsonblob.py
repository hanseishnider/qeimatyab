"""
بسیاری از فروشگاه‌ها (Next.js / Nuxt) داده محصول را داخل یک اسکریپت JSON می‌گذارند، نه JSON-LD.
اینجا همه‌ی اسکریپت‌های JSON را می‌خوانیم و فقط قیمتی را قبول می‌کنیم که عنوان محصولش
با عنوان صفحه بخواند (تا قیمت محصولات پیشنهادی/مشابه اشتباهاً برداشته نشود).
"""
from __future__ import annotations

import json

from bs4 import BeautifulSoup

from ..models import RawProduct
from ..normalize import canon_tokens, parse_price

PRICE_KEYS = ("selling_price", "final_price", "sale_price", "current_price", "price")
TITLE_KEYS = ("title_fa", "title", "name", "title_en", "name_fa")
MAX_JSON_CHARS = 3_000_000


def _walk(obj, title: str | None, out: list[tuple[str, float]], depth: int = 0):
    if depth > 14:
        return
    if isinstance(obj, dict):
        for k in TITLE_KEYS:
            v = obj.get(k)
            if isinstance(v, str) and 3 <= len(v) <= 200:
                title = v
                break
        for k in PRICE_KEYS:
            if k in obj and not isinstance(obj[k], (dict, list)):
                price = parse_price(obj[k])
                if price and title:
                    out.append((title, price))
                    break
        for v in obj.values():
            if isinstance(v, (dict, list)):
                _walk(v, title, out, depth + 1)
    elif isinstance(obj, list):
        for v in obj[:200]:
            _walk(v, title, out, depth + 1)


def _similarity(a: str, b: str) -> float:
    ta, tb = set(canon_tokens(a)), set(canon_tokens(b))
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / min(len(ta), len(tb))


def from_jsonblobs(soup: BeautifulSoup, page_titles: list[str | None]) -> RawProduct | None:
    refs = [t for t in page_titles if t]
    if not refs:
        return None
    candidates: list[tuple[str, float]] = []
    for tag in soup.find_all("script"):
        stype = (tag.get("type") or "").lower()
        if "json" not in stype and tag.get("id") not in {"__NEXT_DATA__", "__NUXT_DATA__"}:
            continue
        if "ld+json" in stype:
            continue
        raw = tag.string or tag.get_text()
        if not raw or len(raw) > MAX_JSON_CHARS:
            continue
        try:
            data = json.loads(raw, strict=False)
        except ValueError:
            continue
        _walk(data, None, candidates)

    scored = [(max(_similarity(title, r) for r in refs), title, price) for title, price in candidates]
    scored = [x for x in scored if x[0] >= 0.6]
    if not scored:
        return None
    best = max(x[0] for x in scored)
    close = [x for x in scored if x[0] >= best - 0.05]
    _, title, price = min(close, key=lambda x: x[2])
    return RawProduct(name=title, price=price, currency=None, source="json")
