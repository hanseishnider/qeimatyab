from __future__ import annotations

import re
from datetime import datetime, timezone
from urllib.parse import urlparse

from bs4 import BeautifulSoup

from ..installments import detect_installments
from ..models import Offer
from ..normalize import to_en_digits, to_toman
from ..stores import store_info
from .jsonblob import from_jsonblobs
from .jsonld import from_jsonld
from .meta import collect_metas, from_meta
from .text import count_prices, from_text

_NON_VISIBLE = ["script", "style", "noscript", "template"]


def domain_of(url: str) -> str:
    host = urlparse(url).hostname or ""
    return host[4:] if host.startswith("www.") else host


def price_in_text(toman: int, visible: str) -> bool:
    """آیا همین عدد (با یا بدون جداکننده هزارگان) در متن قابل‌مشاهده‌ی صفحه آمده؟"""
    return f"{toman:,}" in visible or re.search(rf"(?<!\d){toman}(?!\d)", visible) is not None


def _resolve_price(amount: float, currency: str | None, visible: str) -> tuple[int | None, bool, bool]:
    """(قیمت تومان، واحد مشخص است؟، با متن صفحه تطبیق دارد؟). واحد نامشخص را با متن صفحه حل می‌کنیم."""
    toman, known = to_toman(amount, currency)
    verified = toman is not None and price_in_text(toman, visible)
    if not known:
        if verified:
            known = True
        else:  # شاید عدد به ریال بوده: اگر عدد/۱۰ در صفحه دیده شد، همان درست است
            alt = int(round(amount / 10))
            if alt >= 1000 and price_in_text(alt, visible):
                return alt, True, True
    return toman, known, verified


def extract_offer(html: str, url: str, hit_title: str = "", kind: str = "unknown") -> Offer | None:
    """
    ترتیب منابع قیمت: JSON-LD ← متاتگ/microdata ← اسکریپت JSON صفحه ← متن صفحه (فقط صفحه محصول).
    بدون قیمت، یا صفحه لیست محصولات = None.
    """
    soup = BeautifulSoup(html, "lxml")
    metas = collect_metas(soup)

    ld, is_listing = from_jsonld(soup)
    if is_listing:
        return None
    meta = from_meta(soup, metas)

    h1_tag = soup.find("h1")
    h1 = h1_tag.get_text(" ", strip=True) if h1_tag else ""
    page_title = metas.get("og:title") or (soup.title.get_text(strip=True) if soup.title else "")
    blob = from_jsonblobs(soup, [ld.name if ld else None, meta.name if meta else None, h1, page_title, hit_title])

    # اقساط به اسکریپت‌ها و لینک‌ها نیاز دارد؛ قبل از حذف آن‌ها تشخیص می‌دهیم
    installments = detect_installments(soup)

    for t in soup(_NON_VISIBLE):
        t.decompose()
    visible = to_en_digits(soup.get_text(" ", strip=True))

    price_src = next((r for r in (ld, meta, blob) if r and r.price), None)
    if price_src is None and kind != "listing":
        price_src = from_text(visible, h1)
    if price_src is None:
        return None

    toman, known, verified = _resolve_price(price_src.price, price_src.currency, visible)
    if toman is None:
        return None

    if price_src.source == "text":
        confidence = "low"
    else:
        confidence = "high" if known else "medium"

    def pick(attr: str):
        for r in (ld, meta, blob, price_src):
            value = getattr(r, attr) if r is not None else None
            if value is not None and value != "":  # False معتبر است (ناموجود)
                return value
        return None

    domain = domain_of(url)
    known_store = store_info(domain)
    title = pick("name") or h1 or hit_title or domain
    store_name = (known_store[0] if known_store else None) or metas.get("og:site_name") or pick("store_name") or domain

    return Offer(
        url=url, domain=domain, store_name=store_name, title=title.strip(),
        price_toman=toman, price_confidence=confidence, price_source=price_src.source,
        in_stock=pick("in_stock"), installments=installments,
        store_address=pick("store_address"), verified=verified,
        checked_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        store_tier=known_store[1] if known_store else None,
    )


def diagnose(html: str) -> dict:
    """خلاصه‌ی فنی یک صفحه، برای پیدا کردن دلیل «بدون قیمت». فقط در لاگ سرور نوشته می‌شود."""
    soup = BeautifulSoup(html, "lxml")
    metas = collect_metas(soup)
    ld_types: list[str] = []
    for tag in soup.find_all("script", type="application/ld+json"):
        ld_types += re.findall(r'"@type"\s*:\s*"([^"]+)"', tag.string or tag.get_text() or "")
    scripts = soup.find_all("script")
    json_ids = [t.get("id") for t in scripts if t.get("id") and "json" in (t.get("type") or "").lower() or t.get("id") == "__NEXT_DATA__"]
    for t in soup(_NON_VISIBLE):
        t.decompose()
    visible = to_en_digits(soup.get_text(" ", strip=True))
    return {
        "bytes": len(html),
        "title": (soup.title.get_text(strip=True)[:60] if soup.title else ""),
        "h1": bool(soup.find("h1")),
        "og_type": metas.get("og:type"),
        "ld_types": sorted(set(ld_types))[:6],
        "json_script_ids": json_ids[:5],
        "n_scripts": len(scripts),
        "price_mentions": count_prices(visible),
        "visible_chars": len(visible),
    }
