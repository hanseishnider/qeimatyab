"""تشخیص خودکار پشتیبانی از اقساط / اسنپ‌پی / دیجی‌پی. نتیجه «احتمالی» است."""
from __future__ import annotations

from bs4 import BeautifulSoup

from .models import Installments
from .normalize import norm_text

PROVIDERS = {
    "snapppay": ("اسنپ‌پی", ("snapppay", "snapp pay", "snappay", "اسنپ پی")),
    "digipay": ("دیجی‌پی", ("digipay", "دیجی پی")),
    "torobpay": ("ترب‌پی", ("torobpay", "ترب پی")),
    "azki": ("ازکی", ("azki", "ازکی")),
}
GENERIC = ("خرید اقساطی", "پرداخت اقساطی", "اقساطی", "اقساط")


def _attr_haystack(soup: BeautifulSoup) -> str:
    parts: list[str] = []
    for tag in soup.find_all(["script", "img", "a", "link", "iframe"]):
        for attr in ("src", "href", "alt", "title", "data-src"):
            v = tag.get(attr)
            if isinstance(v, str):
                parts.append(v)
    return norm_text(" ".join(parts))


def detect_installments(soup: BeautifulSoup) -> Installments:
    attrs = _attr_haystack(soup)
    visible = norm_text(" ".join(
        t for t in soup.find_all(string=True)
        if t.parent is not None and t.parent.name not in {"script", "style", "noscript", "template"}
    ))

    found: dict[str, str] = {}
    for key, (_, aliases) in PROVIDERS.items():
        if any(a in attrs for a in aliases):
            found[key] = "high"
        elif any(a in visible for a in aliases):
            found[key] = "medium"

    if found:
        best = "high" if "high" in found.values() else "medium"
        return Installments(True, [PROVIDERS[k][0] for k in found], best)
    if any(g in visible for g in GENERIC):
        return Installments(True, [], "low")
    return Installments()
