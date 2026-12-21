from collections.abc import Awaitable, Callable, Mapping, Sequence
from datetime import timedelta
from typing import Generic, TypeVar

from .._decorators import DEFAULT, TTL
from .._missing import Missing
from .cache import MemoryCache

T = TypeVar("T")


class AsyncMemoryCache(Generic[T]):
    """A local backend for async decorators with request-owned loaders."""

    def __init__(self, *, max_entries: int, ttl: timedelta | None = None) -> None:
        self._store = MemoryCache[T](max_entries, ttl=ttl, request_scoped=True)

    async def remember(
        self, key: str, load: Callable[[], Awaitable[T]], *, ttl: TTL = DEFAULT
    ) -> T:
        return await self._store.remember_async(key, load, ttl=ttl)

    async def get_many(self, keys: Sequence[str]) -> list[T | Missing]:
        return self._store.get_many(keys)

    async def add_many(self, values: Mapping[str, T], *, ttl: TTL = DEFAULT) -> int:
        return self._store.add_many(values, ttl=ttl)

    async def delete(self, key: str) -> bool:
        return self._store.delete(key)

    async def delete_many(self, keys: Sequence[str]) -> int:
        return self._store.delete_many(keys)
