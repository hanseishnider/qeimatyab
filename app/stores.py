"""فهرست دستی فروشگاه‌های شناخته‌شده. دامنه‌های ناشناخته هم نمایش داده می‌شوند، فقط بدون برچسب."""
from __future__ import annotations

# دامنه: (نام فارسی، رده)
KNOWN_STORES: dict[str, tuple[str, str]] = {
    "digikala.com": ("دیجی‌کالا", "بزرگ"),
    "technolife.com": ("تکنولایف", "بزرگ"),
    "snappshop.ir": ("اسنپ‌شاپ", "بزرگ"),
    "basalam.com": ("باسلام", "بازارچه"),
}
TIER_RANK = {"بزرگ": 0, "بازارچه": 1}


def store_info(domain: str) -> tuple[str, str] | None:
    d = domain.lower().removeprefix("www.")
    for known, info in KNOWN_STORES.items():
        if d == known or d.endswith("." + known):
            return info
    return None
