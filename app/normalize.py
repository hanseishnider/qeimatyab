"""نرمال‌سازی متن فارسی، قیمت و محاسبه ارتباط نتیجه با عبارت جستجو."""
from __future__ import annotations

import re

_PERSIAN = "۰۱۲۳۴۵۶۷۸۹"
_ARABIC = "٠١٢٣٤٥٦٧٨٩"
_TABLE = {ord(c): str(i) for i, c in enumerate(_PERSIAN)}
_TABLE.update({ord(c): str(i) for i, c in enumerate(_ARABIC)})
_TABLE.update({ord("٬"): ",", ord("٫"): "."})

STOPWORDS = {
    "خرید", "قیمت", "فروش", "و", "با", "در", "برای", "از", "یک", "مدل",
    "اقساطی", "اصل", "اورجینال", "the", "a", "buy", "price", "for", "and",
}


def to_en_digits(s: str) -> str:
    return s.translate(_TABLE)


def norm_text(s: str) -> str:
    s = to_en_digits(s or "")
    s = s.replace("ي", "ی").replace("ك", "ک")
    s = s.replace("\u200c", " ").replace("\u200f", "").replace("\u200e", "")
    return re.sub(r"\s+", " ", s.lower()).strip()


def tokenize(s: str) -> list[str]:
    return re.findall(r"[^\W_]+", norm_text(s))


def parse_price(value) -> float | None:
    """'۱٬۲۵۰٬۰۰۰' یا '1,250,000' یا 12500000.0 را به عدد تبدیل می‌کند."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value) if value > 0 else None
    s = to_en_digits(str(value))
    s = re.sub(r"[^\d.,]", "", s)
    if not s:
        return None
    if s.count(".") > 1:
        s = s.replace(".", "")
    s = s.replace(",", "")
    try:
        n = float(s)
    except ValueError:
        return None
    return n if n > 0 else None


def to_toman(amount: float, currency: str | None) -> tuple[int | None, bool]:
    """(قیمت به تومان، آیا واحد پول صریحاً مشخص بود). واحد نامشخص = تومان فرض می‌شود."""
    cur = (currency or "").strip().upper()
    if cur in {"IRR", "RIAL", "RIALS", "ریال"}:
        toman, known = amount / 10, True
    elif cur in {"IRT", "TOMAN", "TOMANS", "تومان"}:
        toman, known = amount, True
    else:
        toman, known = amount, False
    if toman < 1000:
        return None, known
    return int(round(toman)), known


def relevance(query: str, text: str) -> float:
    """نسبت کلمات مهم جستجو که در متن هستند؛ کلمه‌های عددی (مثل a56) اجباری‌اند."""
    q = [t for t in tokenize(query) if t not in STOPWORDS]
    if not q:
        return 1.0
    words = tokenize(text)
    bag, joined = set(words), "".join(words)

    def has(tok: str) -> bool:
        if tok in bag:
            return True
        return any(ch.isdigit() for ch in tok) and tok in joined

    for tok in q:
        if any(ch.isdigit() for ch in tok) and not has(tok):
            return 0.0
    return sum(has(t) for t in q) / len(q)
