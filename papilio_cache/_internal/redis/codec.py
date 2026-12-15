from collections.abc import Awaitable, Callable, Mapping, Sequence
from pickle import dumps, loads
from typing import TYPE_CHECKING, Generic, Protocol, TypeVar, cast, overload

from .._decorators import DEFAULT, TTL, AsyncDecorators
from .._missing import MISSING, Missing

if TYPE_CHECKING:
    from .cache import RedisCache

T = TypeVar("T")
D = TypeVar("D")
_OBJECT_PROTOCOL = 5


class Codec(Protocol[T]):
    """Translate a value type to and from Redis bytes."""

    def encode(self, value: T, /) -> bytes: ...
    def decode(self, value: bytes, /) -> T: ...


class ObjectCodec:
    """Restore importable Python classes from bytes written by trusted producers."""

    @staticmethod
    def encode(value: object, /) -> bytes:
        return dumps(value, _OBJECT_PROTOCOL)

    decode = staticmethod(cast(Callable[[bytes], object], loads))


class TypedRedisCache(AsyncDecorators[T], Generic[T]):
    """A decoded view of an existing Redis cache."""

    def __init__(
        self, raw: "RedisCache", codec: Codec[T], /, *, return_loaded: bool = False
    ) -> None:
        self._raw = raw
        self._encode = codec.encode
        self._decode = codec.decode
        self._return_loaded = return_loaded

    @overload
    async def get(self, key: str) -> T | Missing: ...

    @overload
    async def get(self, key: str, default: D) -> T | D: ...

    async def get(self, key: str, default: D | Missing = MISSING) -> T | D | Missing:
        value = await self._raw.get(key)
        return default if value is MISSING else self._decode(value)

    @overload
    async def get_many(self, keys: Sequence[str]) -> list[T | Missing]: ...

    @overload
    async def get_many(self, keys: Sequence[str], default: D) -> list[T | D]: ...

    async def get_many(
        self, keys: Sequence[str], default: D | Missing = MISSING
    ) -> Sequence[T | D | Missing]:
        values = await self._raw.get_many(keys)
        decode = self._decode
        return [default if value is MISSING else decode(value) for value in values]

    async def set(self, key: str, value: T, *, ttl: TTL = DEFAULT) -> None:
        payload = self._encode(value)
        await self._raw.set(key, payload, ttl=ttl)

    async def set_many(self, values: Mapping[str, T], *, ttl: TTL = DEFAULT) -> None:
        entries = self._encode_many(values)
        await self._raw.set_many(entries, ttl=ttl)

    async def add(self, key: str, value: T, *, ttl: TTL = DEFAULT) -> bool:
        payload = self._encode(value)
        return await self._raw.add(key, payload, ttl=ttl)

    async def add_many(self, values: Mapping[str, T], *, ttl: TTL = DEFAULT) -> int:
        entries = self._encode_many(values)
        return await self._raw.add_many(entries, ttl=ttl)

    async def delete(self, key: str) -> bool:
        return await self._raw.delete(key)

    async def delete_many(self, keys: Sequence[str]) -> int:
        return await self._raw.delete_many(keys)

    async def remember(
        self, key: str, load: Callable[[], Awaitable[T]], *, ttl: TTL = DEFAULT
    ) -> T:
        original: tuple[bytes, T] | None = None

        async def encode() -> bytes:
            nonlocal original
            value = await load()
            payload = self._encode(value)
            if self._return_loaded:
                original = (payload, value)
            return payload

        payload = await self._raw.remember(key, encode, ttl=ttl)
        if original is not None and payload is original[0]:
            return original[1]
        return self._decode(payload)

    def _encode_many(self, values: Mapping[str, T]) -> dict[str, bytes]:
        encode = self._encode
        return {key: encode(value) for key, value in values.items()}
