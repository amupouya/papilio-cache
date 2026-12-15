from collections.abc import Awaitable, Callable, Coroutine, Mapping, Sequence
from datetime import timedelta
from functools import wraps
from typing import Concatenate, ParamSpec, Protocol, TypeVar

from ._batch import Batch
from ._missing import Missing
from ._ttl import DefaultTTL

P = ParamSpec("P")
K = TypeVar("K")
T = TypeVar("T")
R = TypeVar("R")
TTL = timedelta | None | DefaultTTL
DEFAULT = DefaultTTL.TOKEN


class AsyncStore(Protocol[T]):
    async def remember(
        self, key: str, load: Callable[[], Awaitable[T]], *, ttl: TTL
    ) -> T: ...
    async def get_many(self, keys: Sequence[str]) -> Sequence[T | Missing]: ...
    async def add_many(self, values: Mapping[str, T], *, ttl: TTL) -> int: ...
    async def set(self, key: str, value: T, *, ttl: TTL) -> None: ...
    async def set_many(self, values: Mapping[str, T], *, ttl: TTL) -> None: ...
    async def delete(self, key: str) -> bool: ...
    async def delete_many(self, keys: Sequence[str]) -> int: ...


class AsyncDecorators(AsyncStore[T], Protocol[T]):
    def cached(
        self, *, key: Callable[P, str], ttl: TTL = DEFAULT
    ) -> Callable[
        [Callable[P, Awaitable[T]]], Callable[P, Coroutine[object, object, T]]
    ]:
        """Cache an async function's result under an explicit key."""
        remember = self.remember

        def decorate(
            load: Callable[P, Awaitable[T]],
        ) -> Callable[P, Coroutine[object, object, T]]:
            @wraps(load)
            async def wrapped(*args: P.args, **kwargs: P.kwargs) -> T:
                name = key(*args, **kwargs)
                return await remember(name, lambda: load(*args, **kwargs), ttl=ttl)

            return wrapped

        return decorate

    def cache_many(
        self, *, key: Callable[Concatenate[K, P], str], ttl: TTL = DEFAULT
    ) -> Callable[
        [Callable[Concatenate[Sequence[K], P], Awaitable[Mapping[K, T]]]],
        Callable[Concatenate[Sequence[K], P], Coroutine[object, object, dict[K, T]]],
    ]:
        """Run one batch loader for unique identifiers missed by the cache."""
        get_many = self.get_many
        add_many = self.add_many

        def decorate(
            load: Callable[Concatenate[Sequence[K], P], Awaitable[Mapping[K, T]]],
        ) -> Callable[
            Concatenate[Sequence[K], P], Coroutine[object, object, dict[K, T]]
        ]:
            @wraps(load)
            async def wrapped(
                items: Sequence[K], /, *args: P.args, **kwargs: P.kwargs
            ) -> dict[K, T]:
                if not items:
                    return {}
                keys = {
                    item: key(item, *args, **kwargs) for item in dict.fromkeys(items)
                }
                values = keys.values()
                values_tuple = tuple(values)
                hits = await get_many(values_tuple)
                batch = Batch(keys, hits)
                if batch.missing:
                    loaded = await load(batch.missing, *args, **kwargs)
                    writes = batch.fill(loaded)
                    if writes:
                        await add_many(writes, ttl=ttl)
                return batch.result()

            return wrapped

        return decorate

    def put(
        self, *, key: Callable[P, str], ttl: TTL = DEFAULT
    ) -> Callable[
        [Callable[P, Awaitable[T]]], Callable[P, Coroutine[object, object, T]]
    ]:
        """Store the successful result of an async function."""
        store = self.set

        def decorate(
            function: Callable[P, Awaitable[T]],
        ) -> Callable[P, Coroutine[object, object, T]]:
            @wraps(function)
            async def wrapped(*args: P.args, **kwargs: P.kwargs) -> T:
                value = await function(*args, **kwargs)
                cache_key = key(*args, **kwargs)
                await store(cache_key, value, ttl=ttl)
                return value

            return wrapped

        return decorate

    def put_many(
        self, *, key: Callable[[K], str], ttl: TTL = DEFAULT
    ) -> Callable[
        [Callable[P, Awaitable[Mapping[K, T]]]],
        Callable[P, Coroutine[object, object, Mapping[K, T]]],
    ]:
        """Store the successful mapping result of an async function."""
        store = self.set_many

        def decorate(
            function: Callable[P, Awaitable[Mapping[K, T]]],
        ) -> Callable[P, Coroutine[object, object, Mapping[K, T]]]:
            @wraps(function)
            async def wrapped(*args: P.args, **kwargs: P.kwargs) -> Mapping[K, T]:
                values = await function(*args, **kwargs)
                entries = {key(item): value for item, value in values.items()}
                await store(entries, ttl=ttl)
                return values

            return wrapped

        return decorate

    def invalidate(
        self, *, key: Callable[P, str]
    ) -> Callable[
        [Callable[P, Awaitable[R]]], Callable[P, Coroutine[object, object, R]]
    ]:
        """Delete one key after the decorated async function succeeds."""
        delete = self.delete

        def decorate(
            function: Callable[P, Awaitable[R]],
        ) -> Callable[P, Coroutine[object, object, R]]:
            @wraps(function)
            async def wrapped(*args: P.args, **kwargs: P.kwargs) -> R:
                result = await function(*args, **kwargs)
                cache_key = key(*args, **kwargs)
                await delete(cache_key)
                return result

            return wrapped

        return decorate

    def invalidate_many(
        self, *, keys: Callable[P, Sequence[str]]
    ) -> Callable[
        [Callable[P, Awaitable[R]]], Callable[P, Coroutine[object, object, R]]
    ]:
        """Delete a batch of keys after the decorated async function succeeds."""
        delete_many = self.delete_many

        def decorate(
            function: Callable[P, Awaitable[R]],
        ) -> Callable[P, Coroutine[object, object, R]]:
            @wraps(function)
            async def wrapped(*args: P.args, **kwargs: P.kwargs) -> R:
                result = await function(*args, **kwargs)
                cache_keys = keys(*args, **kwargs)
                await delete_many(cache_keys)
                return result

            return wrapped

        return decorate
