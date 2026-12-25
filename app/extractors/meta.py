"""استخراج از متاتگ‌ها (Open Graph / product) و microdata."""
from __future__ import annotations

from bs4 import BeautifulSoup

from ..models import RawProduct
from ..normalize import parse_price

PRICE_KEYS = ("product:price:amount", "og:price:amount", "product:sale_price:amount",
              "product_price", "price", "product:price")
CURRENCY_KEYS = ("product:price:currency", "og:price:currency", "pricecurrency", "currency")
AVAIL_KEYS = ("product:availability", "og:availability", "availability")


def collect_metas(soup: BeautifulSoup) -> dict[str, str]:
    metas: dict[str, str] = {}
    for tag in soup.find_all("meta"):
        key = tag.get("property") or tag.get("name") or tag.get("itemprop")
        content = tag.get("content")
        if key and content and key.lower() not in metas:
            metas[key.lower()] = content.strip()
    return metas


def _first(metas: dict[str, str], keys) -> str | None:
    return next((metas[k] for k in keys if k in metas), None)


def from_meta(soup: BeautifulSoup, metas: dict[str, str] | None = None) -> RawProduct | None:
    metas = metas if metas is not None else collect_metas(soup)
    price = parse_price(_first(metas, PRICE_KEYS))
    currency = _first(metas, CURRENCY_KEYS)

    if price is None:
        el = soup.find(attrs={"itemprop": "price"})
        if el is not None:
            price = parse_price(el.get("content") or el.get_text())
        cur_el = soup.find(attrs={"itemprop": "priceCurrency"})
        if cur_el is not None and not currency:
            currency = cur_el.get("content") or cur_el.get_text(strip=True)

    avail = (_first(metas, AVAIL_KEYS) or "").lower().replace(" ", "")
    in_stock = None
    if avail:
        if any(k in avail for k in ("outofstock", "soldout")):
            in_stock = False
        elif "instock" in avail or "available" in avail:
            in_stock = True

    if price is None:
        return None
    return RawProduct(
        name=metas.get("og:title") or None,
        price=price, currency=currency, in_stock=in_stock,
        image=metas.get("og:image"), store_name=metas.get("og:site_name"), source="meta",
    )
