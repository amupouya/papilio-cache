from collections.abc import Awaitable, Callable, Mapping, Sequence
from datetime import timedelta
from typing import TypeVar, cast, overload

from redis.asyncio import Redis, RedisCluster

from .._internal._decorators import AsyncDecorators
from .._internal._flight import Flights
from .._internal._missing import MISSING, Missing
from .._internal._ttl import DefaultTTL, positive_ttl
from ._codec import Codec, TypedRedisCache

D = TypeVar("D")
T = TypeVar("T")
_MILLISECOND = timedelta(milliseconds=1)


def _milliseconds(ttl: timedelta | None) -> int | None:
    if ttl is None:
        return None
    whole, remainder = divmod(positive_ttl(ttl), _MILLISECOND)
    return whole + bool(remainder)


class RedisCache(AsyncDecorators[bytes]):
    """A shared cache of bytes that borrows an application-owned Redis client."""

    def __init__(
        self, client: Redis, *, namespace: str, ttl: timedelta | None = None
    ) -> None:
        if client.connection_pool.connection_kwargs.get("decode_responses"):
            raise ValueError("RedisCache requires decode_responses=False.")
        self._setup(client, namespace, ttl, client.mget, client.mset, transaction=True)

    @staticmethod
    def from_cluster(
        client: RedisCluster, *, namespace: str, ttl: timedelta | None = None
    ) -> "RedisCache":
        """Create a cache using an application-owned async Redis Cluster client."""
        from ._cluster import ClusterCache

        return ClusterCache(client, namespace=namespace, ttl=ttl)

    def _setup(
        self,
        client: Redis | RedisCluster,
        namespace: str,
        ttl: timedelta | None,
        mget: Callable[[list[str]], Awaitable[object]],
        mset: Callable[[dict[str, bytes]], Awaitable[object]],
        *,
        transaction: bool,
    ) -> None:
        if not namespace:
            raise ValueError("Redis cache namespace must be nonempty.")
        self._client = client
        self._mget = mget
        self._mset = mset
        self._transaction = transaction
        self._prefix = f"{len(namespace)}:{namespace}:"
        self._ttl = _milliseconds(ttl)
        self._loads: Flights[bytes] | None = None

    def with_codec(self, codec: Codec[T], /) -> TypedRedisCache[T]:
        """Bind an explicit codec without changing the raw cache."""
        return TypedRedisCache(self, codec)

    @overload
    async def get(self, key: str) -> bytes | Missing: ...

    @overload
    async def get(self, key: str, default: D) -> bytes | D: ...

    async def get(
        self, key: str, default: D | Missing = MISSING
    ) -> bytes | D | Missing:
        """Return the cached bytes or the default for an absent or expired key."""
        value = await self._client.get(self._prefix + key)
        return default if value is None else cast(bytes, value)

    @overload
    async def get_many(self, keys: Sequence[str]) -> list[bytes | Missing]: ...

    @overload
    async def get_many(self, keys: Sequence[str], default: D) -> list[bytes | D]: ...

    async def get_many(
        self, keys: Sequence[str], default: D | Missing = MISSING
    ) -> Sequence[bytes | D | Missing]:
        """Return one value per input key using Redis batch reads."""
        if not keys:
            return []
        names = [self._prefix + key for key in keys]
        result = await self._mget(names)
        return [
            default if value is None else value
            for value in cast(list[bytes | None], result)
        ]

    async def set(
        self,
        key: str,
        value: bytes,
        *,
        ttl: timedelta | None | DefaultTTL = DefaultTTL.TOKEN,
    ) -> None:
        """Store bytes and replace the key's expiration deadline."""
        duration = self._ttl if ttl is DefaultTTL.TOKEN else _milliseconds(ttl)
        if self._loads is not None:
            self._loads.invalidate(key)
        await self._client.set(self._prefix + key, value, px=duration)

    async def set_many(
        self,
        values: Mapping[str, bytes],
        *,
        ttl: timedelta | None | DefaultTTL = DefaultTTL.TOKEN,
    ) -> None:
        """Store entries in one Redis batch with the same TTL."""
        duration = self._ttl if ttl is DefaultTTL.TOKEN else _milliseconds(ttl)
        if not values:
            return
        if self._loads is not None:
            for key in values:
                self._loads.invalidate(key)
        if duration is None:
            entries = {self._prefix + key: value for key, value in values.items()}
            await self._mset(entries)
            return

        async with self._client.pipeline(transaction=self._transaction) as batch:
            for key, value in values.items():
                batch.set(self._prefix + key, value, px=duration)
            await batch.execute()

    async def add(
        self,
        key: str,
        value: bytes,
        *,
        ttl: timedelta | None | DefaultTTL = DefaultTTL.TOKEN,
    ) -> bool:
        """Atomically store bytes if the key is absent or expired."""
        duration = self._ttl if ttl is DefaultTTL.TOKEN else _milliseconds(ttl)
        stored = await self._client.set(self._prefix + key, value, nx=True, px=duration)
        return stored is True

    async def add_many(
        self,
        values: Mapping[str, bytes],
        *,
        ttl: timedelta | None | DefaultTTL = DefaultTTL.TOKEN,
    ) -> int:
        """Insert missing keys in one pipeline and return the number inserted."""
        duration = self._ttl if ttl is DefaultTTL.TOKEN else _milliseconds(ttl)
        if not values:
            return 0
        async with self._client.pipeline(transaction=self._transaction) as batch:
            for key, value in values.items():
                batch.set(self._prefix + key, value, nx=True, px=duration)
            results = await batch.execute()
        return sum(result is True for result in results)

    async def delete(self, key: str) -> bool:
        """Remove a live entry and report whether it existed."""
        if self._loads is not None:
            self._loads.invalidate(key)
        deleted = await self._client.delete(self._prefix + key)
        return deleted != 0

    async def delete_many(self, keys: Sequence[str]) -> int:
        """Remove requested live keys using Redis batch deletion."""
        if not keys:
            return 0
        if self._loads is not None:
            for key in keys:
                self._loads.invalidate(key)
        return await self._client.delete(*(self._prefix + key for key in keys))

    async def remember(
        self,
        key: str,
        load: Callable[[], Awaitable[bytes]],
        *,
        ttl: timedelta | None | DefaultTTL = DefaultTTL.TOKEN,
    ) -> bytes:
        """Share a loader in this instance and avoid overwriting a competing write."""
        cached = await self.get(key)
        if cached is not MISSING:
            return cached
        duration = self._ttl if ttl is DefaultTTL.TOKEN else _milliseconds(ttl)
        prefix_key = self._prefix + key

        async def store(value: bytes) -> bytes:
            stored = await self._client.set(prefix_key, value, nx=True, px=duration)
            if stored is True:
                return value
            return await self.get(key, default=value)

        if self._loads is None:
            self._loads = Flights()
        return await self._loads.run(key, load, store)
