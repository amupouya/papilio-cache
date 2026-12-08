from collections.abc import Sequence
from datetime import timedelta
from typing import Generic, TypeVar

from .._internal._ttl import positive_ttl
from ..memory import MemoryCache

T = TypeVar("T")


class LocalTier(Generic[T]):
    def __init__(self, max_entries: int, ttl: timedelta) -> None:
        self.cache = MemoryCache[T](max_entries, ttl=positive_ttl(ttl))
        self.version = 0

    def delete(self, key: str) -> None:
        self.version += 1
        self.cache.delete(key)

    def delete_many(self, keys: Sequence[str]) -> int:
        if not keys:
            return 0
        self.version += 1
        return self.cache.delete_many(keys)

    def clear(self) -> None:
        self.version += 1
        self.cache.clear()
