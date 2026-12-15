"""A bounded local cache backed by a shared async Redis cache."""

from collections.abc import Awaitable, Callable, Mapping, Sequence
from datetime import timedelta
from typing import Generic, Protocol, TypeVar, overload

from ._decorators import DEFAULT, TTL, AsyncDecorators, AsyncStore
from ._missing import MISSING, Missing
from ._ttl import positive_ttl
from .invalidation import LocalInvalidator
from .memory.cache import MemoryCache

D = TypeVar("D")
T = TypeVar("T")


class _LocalTier(Generic[T]):
    def __init__(self, max_entries: int, ttl: timedelta) -> None:
        lifetime = positive_ttl(ttl)
        self.cache = MemoryCache[T](max_entries, ttl=lifetime)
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


class _SharedStore(AsyncStore[T], Protocol[T]):
    async def get(self, key: str) -> T | Missing: ...
    async def add(self, key: str, value: T, *, ttl: TTL) -> bool: ...


class LayeredCache(AsyncDecorators[T], Generic[T]):
    """Keep local copies of values from an application-owned shared cache."""

    def __init__(
        self,
        shared: _SharedStore[T],
        /,
        *,
        max_entries: int,
        local_ttl: timedelta,
        publish_invalidation: Callable[[Sequence[str]], Awaitable[None]] | None = None,
    ) -> None:
        self._shared = shared
        self._local = _LocalTier[T](max_entries, local_ttl)
        self._listener: LocalInvalidator | None = None
        self._publish_invalidation = publish_invalidation

    def invalidator(self, *, namespace: str) -> LocalInvalidator:
        """Enable subscription-aware local caching and return its event handler."""
        if self._listener is not None:
            raise RuntimeError("An invalidator is already bound to this cache.")
        listener = LocalInvalidator(self._local, namespace=namespace)
        self._local.clear()
        self._listener = listener
        return listener

    @overload
    async def get(self, key: str) -> T | Missing: ...

    @overload
    async def get(self, key: str, default: D) -> T | D: ...

    async def get(self, key: str, default: D | Missing = MISSING) -> T | D | Missing:
        """Read a local hit or fetch the value from the shared cache."""
        if not self._local_ready():
            value = await self._shared.get(key)
            return default if value is MISSING else value

        local = self._local
        cached = local.cache.get(key)
        if cached is not MISSING:
            return cached
        version = local.version
        value = await self._shared.get(key)
        if value is MISSING:
            return default
        if local.version == version:
            local.cache.set(key, value)
        return value

    @overload
    async def get_many(self, keys: Sequence[str]) -> list[T | Missing]: ...

    @overload
    async def get_many(self, keys: Sequence[str], default: D) -> list[T | D]: ...

    async def get_many(
        self, keys: Sequence[str], default: D | Missing = MISSING
    ) -> Sequence[T | D | Missing]:
        """Fetch unique local misses together and return values in request order."""
        if not keys:
            return []
        if not self._local_ready():
            values = await self._shared.get_many(keys)
            return [default if value is MISSING else value for value in values]

        local = self._local
        by_key = dict.fromkeys(keys)
        unique = tuple(by_key)
        cached = local.cache.get_many(unique)
        pairs = zip(unique, cached)
        hits = dict(pairs)
        misses = [key for key, value in hits.items() if value is MISSING]
        if misses:
            version = local.version
            fetched = await self._shared.get_many(misses)
            found = {
                key: value
                for key, value in zip(misses, fetched)
                if value is not MISSING
            }
            if found and local.version == version:
                local.cache.set_many(found)
            hits.update(found)
        return [default if (value := hits[key]) is MISSING else value for key in keys]

    async def remember(
        self, key: str, load: Callable[[], Awaitable[T]], *, ttl: TTL = DEFAULT
    ) -> T:
        """Use the shared cache's loader on a local miss."""
        if not self._local_ready():
            return await self._shared.remember(key, load, ttl=ttl)

        local = self._local
        cached = local.cache.get(key)
        if cached is not MISSING:
            return cached
        version = local.version
        value = await self._shared.remember(key, load, ttl=ttl)
        if local.version == version:
            local.cache.set(key, value)
        return value

    async def set(self, key: str, value: T, *, ttl: TTL = DEFAULT) -> None:
        """Replace the shared entry and discard its local copy."""
        try:
            await self._shared.set(key, value, ttl=ttl)
        finally:
            self._local.delete(key)
        await self._publish((key,))

    async def set_many(self, values: Mapping[str, T], *, ttl: TTL = DEFAULT) -> None:
        """Write a shared batch and discard its local copies."""
        keys = tuple(values)
        try:
            await self._shared.set_many(values, ttl=ttl)
        finally:
            self._local.delete_many(keys)
        await self._publish(keys)

    async def add(self, key: str, value: T, *, ttl: TTL = DEFAULT) -> bool:
        """Conditionally insert a shared entry and discard its local copy."""
        try:
            return await self._shared.add(key, value, ttl=ttl)
        finally:
            self._local.delete(key)

    async def add_many(self, values: Mapping[str, T], *, ttl: TTL = DEFAULT) -> int:
        """Conditionally insert a shared batch and discard its local copies."""
        keys = tuple(values)
        try:
            return await self._shared.add_many(values, ttl=ttl)
        finally:
            self._local.delete_many(keys)

    async def delete(self, key: str) -> bool:
        """Remove the shared entry and discard its local copy."""
        try:
            removed = await self._shared.delete(key)
        finally:
            self._local.delete(key)
        await self._publish((key,))
        return removed

    async def delete_many(self, keys: Sequence[str]) -> int:
        """Remove shared entries and discard their local copies."""
        names = tuple(keys)
        try:
            removed = await self._shared.delete_many(names)
        finally:
            self._local.delete_many(names)
        await self._publish(names)
        return removed

    async def _publish(self, keys: Sequence[str]) -> None:
        if self._publish_invalidation is not None and keys:
            await self._publish_invalidation(keys)

    def _local_ready(self) -> bool:
        return self._listener is None or self._listener.ready


__all__ = ["MISSING", "LayeredCache", "Missing"]
