from collections.abc import Awaitable, Callable, Mapping, Sequence
from typing import Protocol

from ._decorators import DEFAULT, TTL
from ._missing import Missing


class CacheBackend(Protocol):
    """Application-owned store used by the async module decorators."""

    async def remember(
        self, key: str, load: Callable[[], Awaitable[object]], *, ttl: TTL = DEFAULT
    ) -> object: ...

    async def get_many(self, keys: Sequence[str]) -> Sequence[object | Missing]: ...

    async def add_many(
        self, values: Mapping[str, object], *, ttl: TTL = DEFAULT
    ) -> int: ...

    async def delete(self, key: str) -> bool: ...
