from __future__ import annotations

from urllib.parse import urlparse

from bs4 import BeautifulSoup

from ..installments import detect_installments
from ..models import Offer
from ..normalize import to_toman
from .jsonld import from_jsonld
from .meta import collect_metas, from_meta
from .text import from_text


def domain_of(url: str) -> str:
    host = urlparse(url).hostname or ""
    return host[4:] if host.startswith("www.") else host


def extract_offer(html: str, url: str, hit_title: str = "") -> Offer | None:
    """ترتیب: JSON-LD ← متاتگ/microdata ← متن صفحه. بدون قیمت یا صفحه لیست = None."""
    soup = BeautifulSoup(html, "lxml")
    metas = collect_metas(soup)

    ld, is_listing = from_jsonld(soup)
    if is_listing:
        return None
    meta = from_meta(soup, metas)

    # from_text درخت soup را تغییر می‌دهد؛ پس اقساط را قبل از آن تشخیص می‌دهیم
    installments = detect_installments(soup)
    price_src = next((r for r in (ld, meta) if r and r.price), None) or from_text(soup)
    if price_src is None:
        return None

    toman, known = to_toman(price_src.price, price_src.currency)
    if toman is None:
        return None

    if price_src.source == "text":
        confidence = "low"
    else:
        confidence = "high" if known else "medium"

    def pick(attr: str):
        for r in (ld, meta, price_src):
            value = getattr(r, attr) if r is not None else None
            if value is not None and value != "":  # False معتبر است (ناموجود)
                return value
        return None

    domain = domain_of(url)
    title = pick("name") or hit_title or domain
    store_name = metas.get("og:site_name") or pick("store_name") or domain

    return Offer(
        url=url, domain=domain, store_name=store_name, title=title.strip(),
        price_toman=toman, price_confidence=confidence, price_source=price_src.source,
        in_stock=pick("in_stock"), installments=installments,
        store_address=pick("store_address"),
    )
