from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


class SearchError(Exception):
    """خطای منبع جستجو؛ پیام برای کاربر قابل نمایش است."""


@dataclass
class SearchHit:
    url: str
    title: str = ""
    snippet: str = ""


class SearchProvider(Protocol):
    async def search(self, query: str, limit: int) -> list[SearchHit]: ...
