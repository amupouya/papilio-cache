from collections.abc import Awaitable, Callable, Coroutine, Mapping, Sequence
from functools import wraps
from typing import Concatenate, ParamSpec, Protocol, TypeVar

from .._batch import Batch
from .._decorators import DEFAULT, TTL, AsyncDecorators
from .._missing import Missing

P = ParamSpec("P")
K = TypeVar("K")
T = TypeVar("T")
R = TypeVar("R")


class MemoryStore(Protocol[T]):
    def remember(self, key: str, load: Callable[[], T], *, ttl: TTL) -> T: ...
    async def remember_async(
        self, key: str, load: Callable[[], Awaitable[T]], *, ttl: TTL
    ) -> T: ...
    def get_many(self, keys: Sequence[str]) -> Sequence[T | Missing]: ...
    def add_many(self, values: Mapping[str, T], *, ttl: TTL) -> int: ...
    def set(self, key: str, value: T, *, ttl: TTL) -> None: ...
    def set_many(self, values: Mapping[str, T], *, ttl: TTL) -> None: ...
    def delete(self, key: str) -> bool: ...
    def delete_many(self, keys: Sequence[str]) -> int: ...


class _AsyncMemory(AsyncDecorators[T]):
    def __init__(self, store: MemoryStore[T]) -> None:
        self._store = store

    async def remember(
        self, key: str, load: Callable[[], Awaitable[T]], *, ttl: TTL
    ) -> T:
        return await self._store.remember_async(key, load, ttl=ttl)

    async def get_many(self, keys: Sequence[str]) -> Sequence[T | Missing]:
        return self._store.get_many(keys)

    async def add_many(self, values: Mapping[str, T], *, ttl: TTL) -> int:
        return self._store.add_many(values, ttl=ttl)

    async def set(self, key: str, value: T, *, ttl: TTL) -> None:
        self._store.set(key, value, ttl=ttl)

    async def set_many(self, values: Mapping[str, T], *, ttl: TTL) -> None:
        self._store.set_many(values, ttl=ttl)

    async def delete(self, key: str) -> bool:
        return self._store.delete(key)

    async def delete_many(self, keys: Sequence[str]) -> int:
        return self._store.delete_many(keys)


class MemoryDecorators(MemoryStore[T], Protocol[T]):
    def cached(
        self, *, key: Callable[P, str], ttl: TTL = DEFAULT
    ) -> Callable[[Callable[P, T]], Callable[P, T]]:
        remember = self.remember

        def decorate(load: Callable[P, T]) -> Callable[P, T]:
            @wraps(load)
            def wrapped(*args: P.args, **kwargs: P.kwargs) -> T:
                name = key(*args, **kwargs)
                return remember(name, lambda: load(*args, **kwargs), ttl=ttl)

            return wrapped

        return decorate

    def cache_many(
        self, *, key: Callable[Concatenate[K, P], str], ttl: TTL = DEFAULT
    ) -> Callable[
        [Callable[Concatenate[Sequence[K], P], Mapping[K, T]]],
        Callable[Concatenate[Sequence[K], P], dict[K, T]],
    ]:
        get_many = self.get_many
        add_many = self.add_many

        def decorate(
            load: Callable[Concatenate[Sequence[K], P], Mapping[K, T]],
        ) -> Callable[Concatenate[Sequence[K], P], dict[K, T]]:
            @wraps(load)
            def wrapped(
                items: Sequence[K], /, *args: P.args, **kwargs: P.kwargs
            ) -> dict[K, T]:
                if not items:
                    return {}
                keys = {
                    item: key(item, *args, **kwargs) for item in dict.fromkeys(items)
                }
                values = keys.values()
                values_tuple = tuple(values)
                hits = get_many(values_tuple)
                batch = Batch(keys, hits)
                if batch.missing:
                    loaded = load(batch.missing, *args, **kwargs)
                    writes = batch.fill(loaded)
                    if writes:
                        add_many(writes, ttl=ttl)
                return batch.result()

            return wrapped

        return decorate

    def put(
        self, *, key: Callable[P, str], ttl: TTL = DEFAULT
    ) -> Callable[[Callable[P, T]], Callable[P, T]]:
        store = self.set

        def decorate(function: Callable[P, T]) -> Callable[P, T]:
            @wraps(function)
            def wrapped(*args: P.args, **kwargs: P.kwargs) -> T:
                value = function(*args, **kwargs)
                cache_key = key(*args, **kwargs)
                store(cache_key, value, ttl=ttl)
                return value

            return wrapped

        return decorate

    def put_many(
        self, *, key: Callable[[K], str], ttl: TTL = DEFAULT
    ) -> Callable[[Callable[P, Mapping[K, T]]], Callable[P, Mapping[K, T]]]:
        store = self.set_many

        def decorate(
            function: Callable[P, Mapping[K, T]],
        ) -> Callable[P, Mapping[K, T]]:
            @wraps(function)
            def wrapped(*args: P.args, **kwargs: P.kwargs) -> Mapping[K, T]:
                values = function(*args, **kwargs)
                entries = {key(item): value for item, value in values.items()}
                store(entries, ttl=ttl)
                return values

            return wrapped

        return decorate

    def invalidate(
        self, *, key: Callable[P, str]
    ) -> Callable[[Callable[P, R]], Callable[P, R]]:
        delete = self.delete

        def decorate(function: Callable[P, R]) -> Callable[P, R]:
            @wraps(function)
            def wrapped(*args: P.args, **kwargs: P.kwargs) -> R:
                result = function(*args, **kwargs)
                cache_key = key(*args, **kwargs)
                delete(cache_key)
                return result

            return wrapped

        return decorate

    def invalidate_many(
        self, *, keys: Callable[P, Sequence[str]]
    ) -> Callable[[Callable[P, R]], Callable[P, R]]:
        delete_many = self.delete_many

        def decorate(function: Callable[P, R]) -> Callable[P, R]:
            @wraps(function)
            def wrapped(*args: P.args, **kwargs: P.kwargs) -> R:
                result = function(*args, **kwargs)
                cache_keys = keys(*args, **kwargs)
                delete_many(cache_keys)
                return result

            return wrapped

        return decorate

    def cached_async(
        self, *, key: Callable[P, str], ttl: TTL = DEFAULT
    ) -> Callable[
        [Callable[P, Awaitable[T]]], Callable[P, Coroutine[object, object, T]]
    ]:
        return _AsyncMemory(self).cached(key=key, ttl=ttl)

    def cache_many_async(
        self, *, key: Callable[Concatenate[K, P], str], ttl: TTL = DEFAULT
    ) -> Callable[
        [Callable[Concatenate[Sequence[K], P], Awaitable[Mapping[K, T]]]],
        Callable[Concatenate[Sequence[K], P], Coroutine[object, object, dict[K, T]]],
    ]:
        return _AsyncMemory(self).cache_many(key=key, ttl=ttl)

    def put_async(
        self, *, key: Callable[P, str], ttl: TTL = DEFAULT
    ) -> Callable[
        [Callable[P, Awaitable[T]]], Callable[P, Coroutine[object, object, T]]
    ]:
        return _AsyncMemory(self).put(key=key, ttl=ttl)

    def put_many_async(
        self, *, key: Callable[[K], str], ttl: TTL = DEFAULT
    ) -> Callable[
        [Callable[P, Awaitable[Mapping[K, T]]]],
        Callable[P, Coroutine[object, object, Mapping[K, T]]],
    ]:
        return _AsyncMemory(self).put_many(key=key, ttl=ttl)

    def invalidate_async(
        self, *, key: Callable[P, str]
    ) -> Callable[
        [Callable[P, Awaitable[R]]], Callable[P, Coroutine[object, object, R]]
    ]:
        return _AsyncMemory(self).invalidate(key=key)

    def invalidate_many_async(
        self, *, keys: Callable[P, Sequence[str]]
    ) -> Callable[
        [Callable[P, Awaitable[R]]], Callable[P, Coroutine[object, object, R]]
    ]:
        return _AsyncMemory(self).invalidate_many(keys=keys)
