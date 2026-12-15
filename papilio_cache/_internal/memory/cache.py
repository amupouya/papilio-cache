from collections.abc import Awaitable, Callable, Mapping, Sequence
from datetime import timedelta
from math import inf
from time import monotonic
from typing import Generic, TypeVar, overload

from cachetools import TLRUCache

from .._flight import Flights, RequestFlights
from .._missing import MISSING, Missing
from .._ttl import DefaultTTL
from .decorators import MemoryDecorators
from .options import seconds, validate_capacity

T = TypeVar("T")
D = TypeVar("D")


def _deadline(_key: str, entry: tuple[object, float], now: float) -> float:
    return now + entry[1]


class MemoryCache(MemoryDecorators[T], Generic[T]):
    """An application-owned cache for one process and access thread."""

    def __init__(
        self,
        max_entries: int,
        *,
        ttl: timedelta | None = None,
        clock: Callable[[], float] = monotonic,
        request_scoped: bool = False,
    ) -> None:
        validate_capacity(max_entries)
        duration = seconds(ttl)
        self._ttl = inf if duration is None else duration
        self._entries: TLRUCache[str, tuple[T, float], float] = TLRUCache(
            max_entries, ttu=_deadline, timer=clock
        )
        self._loads: Flights[T] | RequestFlights[T] | None = None
        self._request_scoped = request_scoped

    @overload
    def get(self, key: str) -> T | Missing: ...

    @overload
    def get(self, key: str, default: D) -> T | D: ...

    def get(self, key: str, default: D | Missing = MISSING) -> T | D | Missing:
        """Return the cached value, or the default for an absent or expired key."""
        entry = self._entries.get(key)
        return default if entry is None else entry[0]

    @overload
    def get_many(self, keys: Sequence[str]) -> list[T | Missing]: ...

    @overload
    def get_many(self, keys: Sequence[str], default: D) -> list[T | D]: ...

    def get_many(
        self, keys: Sequence[str], default: D | Missing = MISSING
    ) -> Sequence[T | D | Missing]:
        """Return one value per input key, in input order."""
        get_entry = self._entries.get
        return [
            default if (entry := get_entry(key)) is None else entry[0] for key in keys
        ]

    def set(
        self,
        key: str,
        value: T,
        *,
        ttl: timedelta | None | DefaultTTL = DefaultTTL.TOKEN,
    ) -> None:
        """Store a value and replace its expiration deadline."""
        self._entries[key] = (value, self._duration(ttl))
        if self._loads is not None:
            self._loads.invalidate(key)

    def set_many(
        self,
        values: Mapping[str, T],
        *,
        ttl: timedelta | None | DefaultTTL = DefaultTTL.TOKEN,
    ) -> None:
        """Store entries in mapping order with the same TTL."""
        duration = self._duration(ttl)
        store = self._entries
        for key, value in values.items():
            store[key] = (value, duration)
        if self._loads is not None:
            for key in values:
                self._loads.invalidate(key)

    def add(
        self,
        key: str,
        value: T,
        *,
        ttl: timedelta | None | DefaultTTL = DefaultTTL.TOKEN,
    ) -> bool:
        """Store a value if there is no live entry for the key."""
        duration = self._duration(ttl)
        if key in self._entries:
            return False
        self._entries[key] = (value, duration)
        return True

    def add_many(
        self,
        values: Mapping[str, T],
        *,
        ttl: timedelta | None | DefaultTTL = DefaultTTL.TOKEN,
    ) -> int:
        """Store only missing entries and return the number inserted."""
        duration = self._duration(ttl)
        count = 0
        for key, value in values.items():
            if key not in self._entries:
                self._entries[key] = (value, duration)
                count += 1
        return count

    def delete(self, key: str) -> bool:
        """Remove a live entry and report whether it existed."""
        if self._loads is not None:
            self._loads.invalidate(key)
        try:
            del self._entries[key]
        except KeyError:
            return False
        return True

    def delete_many(self, keys: Sequence[str]) -> int:
        """Remove the requested live keys and return the number removed."""
        delete = self.delete
        return sum(delete(key) for key in keys)

    def clear(self) -> None:
        """Remove all entries from this instance."""
        self._entries.clear()
        if self._loads is not None:
            self._loads.clear()

    def remember(
        self,
        key: str,
        load: Callable[[], T],
        *,
        ttl: timedelta | None | DefaultTTL = DefaultTTL.TOKEN,
    ) -> T:
        """Return a hit or run and store a synchronous loader."""
        cached = self.get(key)
        if cached is not MISSING:
            return cached
        duration = self._duration(ttl)
        loaded = load()
        return self._store_loaded(key, loaded, duration)

    async def remember_async(
        self,
        key: str,
        load: Callable[[], Awaitable[T]],
        *,
        ttl: timedelta | None | DefaultTTL = DefaultTTL.TOKEN,
    ) -> T:
        """Share an async loader for misses on this key."""
        cached = self.get(key)
        if cached is not MISSING:
            return cached
        duration = self._duration(ttl)

        async def store(value: T) -> T:
            return self._store_loaded(key, value, duration)

        if self._loads is None:
            self._loads = RequestFlights() if self._request_scoped else Flights()
        return await self._loads.run(key, load, store)

    def _store_loaded(self, key: str, value: T, duration: float) -> T:
        entry = self._entries.get(key)
        if entry is not None:
            return entry[0]
        self._entries[key] = (value, duration)
        return value

    def _duration(self, ttl: timedelta | None | DefaultTTL) -> float:
        if ttl is DefaultTTL.TOKEN:
            return self._ttl
        duration = seconds(ttl)
        return inf if duration is None else duration
