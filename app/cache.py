from __future__ import annotations

import time
from typing import Any

MISS = object()


class TTLCache:
    """کش ساده در حافظه. بعداً با Redis جایگزین می‌شود."""

    def __init__(self, ttl: int, max_items: int = 2000):
        self.ttl = ttl
        self.max_items = max_items
        self._data: dict[str, tuple[float, Any]] = {}

    def get(self, key: str) -> Any:
        item = self._data.get(key)
        if item is None:
            return MISS
        expires, value = item
        if expires < time.monotonic():
            self._data.pop(key, None)
            return MISS
        return value

    def set(self, key: str, value: Any) -> None:
        if len(self._data) >= self.max_items:
            self._data.pop(next(iter(self._data)))
        self._data[key] = (time.monotonic() + self.ttl, value)
