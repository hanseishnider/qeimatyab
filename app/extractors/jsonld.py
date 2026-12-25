"""استخراج از JSON-LD (schema.org) — دقیق‌ترین منبع قیمت."""
from __future__ import annotations

import json

from bs4 import BeautifulSoup

from ..models import RawProduct
from ..normalize import parse_price

PRODUCT_TYPES = {"Product", "ProductGroup", "IndividualProduct"}
ORG_TYPES = {"Store", "LocalBusiness", "Organization", "OnlineStore", "ElectronicsStore"}


def _walk(obj, depth: int = 0):
    if depth > 8:
        return
    if isinstance(obj, dict):
        yield obj
        for v in obj.values():
            yield from _walk(v, depth + 1)
    elif isinstance(obj, list):
        for v in obj:
            yield from _walk(v, depth + 1)


def _types(node: dict) -> set[str]:
    t = node.get("@type")
    items = t if isinstance(t, list) else [t]
    return {str(x).split("/")[-1].split(":")[-1] for x in items if x}


def _availability(value) -> bool | None:
    if not value:
        return None
    v = str(value).lower()
    if any(k in v for k in ("outofstock", "soldout", "discontinued")):
        return False
    if any(k in v for k in ("instock", "limitedavailability", "onlineonly", "preorder")):
        return True
    return None


def _collect_offers(offers) -> list[tuple[float, str | None, bool | None]]:
    out = []
    items = offers if isinstance(offers, list) else [offers]
    for off in items:
        if not isinstance(off, dict):
            continue
        spec = off.get("priceSpecification")
        spec = spec[0] if isinstance(spec, list) and spec else spec
        spec = spec if isinstance(spec, dict) else {}
        price = None
        for cand in (off.get("price"), off.get("lowPrice"), spec.get("price")):
            price = parse_price(cand)
            if price:
                break
        currency = off.get("priceCurrency") or spec.get("priceCurrency")
        if price:
            out.append((price, currency, _availability(off.get("availability"))))
        if off.get("offers"):
            out.extend(_collect_offers(off["offers"]))
    return out


def _first_str(v) -> str | None:
    if isinstance(v, str):
        return v.strip() or None
    if isinstance(v, list) and v:
        return _first_str(v[0])
    if isinstance(v, dict):
        return _first_str(v.get("url") or v.get("name"))
    return None


def _address(node: dict) -> str | None:
    addr = node.get("address")
    if isinstance(addr, str):
        return addr.strip() or None
    if isinstance(addr, dict):
        parts = [addr.get(k) for k in ("streetAddress", "addressLocality", "addressRegion")]
        text = "، ".join(str(p).strip() for p in parts if p)
        return text or None
    return None


def from_jsonld(soup: BeautifulSoup) -> tuple[RawProduct | None, bool]:
    """(محصول یا None، آیا صفحه لیست/دسته‌بندی است)."""
    products: list[tuple[str | None, float, str | None, bool | None, str | None]] = []
    names: set[str] = set()
    has_group = False
    store_name = store_address = None

    for tag in soup.find_all("script", type="application/ld+json"):
        raw = tag.string or tag.get_text()
        if not raw:
            continue
        try:
            data = json.loads(raw, strict=False)
        except ValueError:
            continue
        for node in _walk(data):
            types = _types(node)
            if types & ORG_TYPES:
                store_name = store_name or _first_str(node.get("name"))
                store_address = store_address or _address(node)
            if types & PRODUCT_TYPES:
                has_group = has_group or "ProductGroup" in types
                name = _first_str(node.get("name"))
                if name:
                    names.add(name)
                image = _first_str(node.get("image"))
                for price, cur, avail in _collect_offers(node.get("offers", [])):
                    products.append((name, price, cur, avail, image))

    if len(names) > 3 and not has_group:
        return None, True  # احتمالاً صفحه لیست محصولات است
    if not products and not names:
        return None, False

    if products:
        name, price, cur, avail, image = min(products, key=lambda p: p[1])
        return RawProduct(name, price, cur, avail, image, store_name, store_address, "jsonld"), False
    return RawProduct(name=next(iter(names)), store_name=store_name,
                      store_address=store_address, source="jsonld"), False
