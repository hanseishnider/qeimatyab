"""آخرین راه: عدد کنار «تومان/ریال» در متن صفحه. فقط برای صفحه‌ای که شبیه صفحه یک محصول باشد."""
from __future__ import annotations

import re

from ..models import RawProduct
from ..normalize import parse_price

_PRICE_RE = re.compile(r"(\d{1,3}(?:,\d{3})+|\d{4,})\s*(تومان|ریال)")
MAX_DISTINCT_PRICES = 3  # صفحه محصول معمولاً ۱ تا ۳ قیمت دارد (قیمت اصلی، قبل تخفیف، ...)؛ بیشتر یعنی لیست


def count_prices(visible: str) -> int:
    return len({m.group(1) for m in _PRICE_RE.finditer(visible)})


def from_text(visible: str, h1: str | None) -> RawProduct | None:
    """visible: متن قابل‌مشاهده‌ی صفحه با ارقام انگلیسی."""
    if not h1:
        return None
    matches = list(_PRICE_RE.finditer(visible))
    if not matches or len({m.group(1) for m in matches}) > MAX_DISTINCT_PRICES:
        return None
    m = matches[0]
    price = parse_price(m.group(1))
    if price is None:
        return None
    return RawProduct(name=h1, price=price, currency="IRR" if m.group(2) == "ریال" else "IRT", source="text")
