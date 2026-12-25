"""آخرین راه: پیدا کردن عدد کنار «تومان/ریال» در متن صفحه. دقت پایین."""
from __future__ import annotations

import re

from bs4 import BeautifulSoup

from ..models import RawProduct
from ..normalize import parse_price, to_en_digits

_PRICE_RE = re.compile(r"(\d{1,3}(?:,\d{3})+|\d{4,})\s*(تومان|ریال)")


def from_text(soup: BeautifulSoup) -> RawProduct | None:
    body = soup.body or soup
    for t in body(["script", "style", "noscript", "nav", "footer", "header"]):
        t.decompose()
    text = to_en_digits(body.get_text(" ", strip=True))
    m = _PRICE_RE.search(text)
    if not m:
        return None
    price = parse_price(m.group(1))
    if price is None:
        return None
    h1 = soup.find("h1")
    return RawProduct(
        name=h1.get_text(" ", strip=True) if h1 else None,
        price=price, currency="IRR" if m.group(2) == "ریال" else "IRT", source="text",
    )
