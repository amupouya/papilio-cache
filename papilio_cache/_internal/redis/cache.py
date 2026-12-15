from collections.abc import Awaitable, Callable, Mapping, Sequence
from datetime import timedelta
from typing import TypeVar, overload

from papilio_redis import Client, ClusterClient
from papilio_redis.exceptions import AuthenticationError, ConnectionError, TimeoutError

from .._decorators import AsyncDecorators
from .._flight import Flights, RequestFlights
from .._missing import MISSING, Missing
from .._ttl import DefaultTTL, positive_ttl
from .codec import Codec, TypedRedisCache
from .objects import ObjectCodec

D = TypeVar("D")
T = TypeVar("T")
_MILLISECOND = timedelta(milliseconds=1)


def _milliseconds(ttl: timedelta | None) -> int | None:
    if ttl is None:
        return None
    lifetime = positive_ttl(ttl)
    whole, remainder = divmod(lifetime, _MILLISECOND)
    return whole + bool(remainder)


class RedisCache(AsyncDecorators[bytes]):
    """A shared cache of bytes that borrows an application-owned Redis client."""

    def __init__(
        self,
        client: Client[bytes] | ClusterClient[bytes],
        *,
        namespace: str,
        ttl: timedelta | None = None,
        request_scoped: bool = False,
        read_through: bool = False,
    ) -> None:
        if client.decode_responses:
            raise ValueError("RedisCache requires decode_responses=False.")
        if not namespace:
            raise ValueError("Redis cache namespace must be nonempty.")
        self._client = client
        self._read_batch: Callable[[list[str]], Awaitable[list[bytes | None]]]
        self._write_batch: Callable[[dict[str, bytes]], Awaitable[bool | list[bool]]]
        if isinstance(client, ClusterClient):
            self._read_batch = client.mget_nonatomic
            self._write_batch = client.mset_nonatomic
            self._transaction = False
        else:
            self._read_batch = client.mget
            self._write_batch = client.mset
            self._transaction = True
        self._prefix = f"{len(namespace)}:{namespace}:"
        self._ttl = _milliseconds(ttl)
        self._loads: Flights[bytes] | RequestFlights[bytes] | None = None
        self._request_scoped = request_scoped
        self._read_through = read_through

    @staticmethod
    def from_cluster(
        client: ClusterClient[bytes], *, namespace: str, ttl: timedelta | None = None
    ) -> "RedisCache":
        """Create a cache using an application-owned Redis Cluster client."""
        return RedisCache(client, namespace=namespace, ttl=ttl)

    def with_codec(self, codec: Codec[T], /) -> TypedRedisCache[T]:
        """Bind an explicit codec without changing the raw cache."""
        return TypedRedisCache(self, codec)

    @staticmethod
    def for_objects(
        client: Client[bytes] | ClusterClient[bytes],
        *,
        namespace: str,
        ttl: timedelta | None = None,
    ) -> TypedRedisCache[object]:
        """Store Python values in a trusted Redis using a versioned format."""
        raw = RedisCache(
            client,
            namespace=f"objects:v1:{namespace}",
            ttl=ttl,
            request_scoped=True,
            read_through=True,
        )
        codec = ObjectCodec()
        return TypedRedisCache(raw, codec, return_loaded=True)

    @overload
    async def get(self, key: str) -> bytes | Missing: ...

    @overload
    async def get(self, key: str, default: D) -> bytes | D: ...

    async def get(
        self, key: str, default: D | Missing = MISSING
    ) -> bytes | D | Missing:
        """Return the cached bytes or the default for an absent or expired key."""
        value = await self._client.get(self._prefix + key)
        return default if value is None else value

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
        try:
            result = await self._read_batch(names)
        except (ConnectionError, TimeoutError) as error:
            if not self._read_through or isinstance(error, AuthenticationError):
                raise
            return [default] * len(keys)
        return [default if value is None else value for value in result]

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
        name = self._prefix + key
        if duration is None:
            await self._client.set(name, value)
        else:
            await self._client.set(name, value, px=duration)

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
            await self._write_batch(entries)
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
        return await self._insert(self._prefix + key, value, duration)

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
        try:
            async with self._client.pipeline(transaction=self._transaction) as batch:
                for key, value in values.items():
                    batch.set(self._prefix + key, value, nx=True, px=duration)
                results = await batch.execute()
        except (ConnectionError, TimeoutError) as error:
            if not self._read_through or isinstance(error, AuthenticationError):
                raise
            return 0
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
        try:
            cached = await self.get(key)
        except (ConnectionError, TimeoutError) as error:
            if not self._read_through or isinstance(error, AuthenticationError):
                raise
            return await load()
        if cached is not MISSING:
            return cached
        duration = self._ttl if ttl is DefaultTTL.TOKEN else _milliseconds(ttl)
        prefix_key = self._prefix + key

        async def store(value: bytes) -> bytes:
            try:
                if await self._insert(prefix_key, value, duration):
                    return value
                return await self.get(key, default=value)
            except (ConnectionError, TimeoutError) as error:
                if not self._read_through or isinstance(error, AuthenticationError):
                    raise
                return value

        if self._loads is None:
            self._loads = RequestFlights() if self._request_scoped else Flights()
        return await self._loads.run(key, load, store)

    async def _insert(self, name: str, value: bytes, ttl: int | None) -> bool:
        if ttl is None:
            return await self._client.set(name, value, nx=True) is True
        return await self._client.set(name, value, nx=True, px=ttl) is True
