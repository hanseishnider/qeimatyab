"""تشخیص نوع صفحه از روی آدرس: صفحه محصول یا فهرست (دسته‌بندی/جستجو/وبلاگ)."""
from __future__ import annotations

from urllib.parse import unquote, urlparse

LISTING_PARTS = (
    "/product-category", "/product-tag", "/category", "/categories", "/cat/", "/search", "/tag/", "/tags/",
    "/brand", "/brands", "/collection", "/blog", "/mag/", "/news", "/compare", "/list", "/page/",
    "/archive", "/تگ", "/دسته", "/برند", "/مقاله", "/وبلاگ",
)
PRODUCT_HINTS = ("/product", "/p/", "/dkp-", "/item", "/prod/", "/good/", "/buy-")


def url_kind(url: str) -> str:
    """'listing' | 'product' | 'unknown'"""
    p = urlparse(url)
    path = unquote(p.path).lower()
    query = p.query.lower()
    if any(part in path for part in LISTING_PARTS) or "q=" in query or "search=" in query:
        return "listing"
    if any(h in path for h in PRODUCT_HINTS):
        return "product"
    return "unknown"
