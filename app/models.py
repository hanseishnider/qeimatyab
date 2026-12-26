from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Installments:
    available: bool = False
    providers: list[str] = field(default_factory=list)
    confidence: str = "none"  # none | low | medium | high


@dataclass
class RawProduct:
    name: str | None = None
    price: float | None = None
    currency: str | None = None
    in_stock: bool | None = None
    image: str | None = None
    store_name: str | None = None
    store_address: str | None = None
    source: str = ""  # jsonld | meta | text


@dataclass
class Offer:
    url: str
    domain: str
    store_name: str
    title: str
    price_toman: int
    price_confidence: str  # high | medium | low
    price_source: str
    in_stock: bool | None
    installments: Installments
    store_address: str | None = None
    relevance: float = 0.0
    verified: bool = False  # قیمت عیناً در متن قابل‌مشاهده‌ی صفحه هم پیدا شد
    checked_at: str = ""  # زمان خواندن صفحه (UTC)
    store_tier: str | None = None  # بزرگ / بازارچه (فقط برای فروشگاه‌های فهرست دستی)
