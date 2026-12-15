from collections.abc import Callable, Coroutine, Hashable, MutableMapping
from datetime import timedelta
from functools import partial, update_wrapper
from typing import (
    Concatenate,
    Generic,
    ParamSpec,
    Protocol,
    Self,
    TypeVar,
    cast,
    overload,
)

from async_lru import alru_cache
from cachetools import LRUCache, TTLCache, cached
from cachetools.keys import typedkey

from .._missing import MISSING
from .options import seconds, validate_capacity

P = ParamSpec("P")
Q = ParamSpec("Q")
R = TypeVar("R")
R_co = TypeVar("R_co", covariant=True)
S = TypeVar("S")


class _BoundMemoized(Protocol[P, R_co]):
    def __call__(self, /, *args: P.args, **kwargs: P.kwargs) -> R_co: ...
    def cache_clear(self) -> None: ...


class Memoized(_BoundMemoized[P, R_co], Protocol[P, R_co]):
    """A memoized synchronous function with its original signature."""

    @property
    def cache_invalidate(self) -> Callable[P, bool]: ...

    @overload
    def __get__(self, instance: None, owner: type[object], /) -> Self: ...

    @overload
    def __get__(
        self: "Memoized[Concatenate[S, Q], R_co]",
        instance: S,
        owner: type[S] | None = None,
        /,
    ) -> _BoundMemoized[Q, R_co]: ...


class AsyncMemoized(Protocol[P, R_co]):
    """A memoized coroutine function with its original signature."""

    async def __call__(self, /, *args: P.args, **kwargs: P.kwargs) -> R_co: ...
    def cache_clear(self) -> None: ...
    def cache_invalidate(self, /, *args: P.args, **kwargs: P.kwargs) -> bool: ...
    async def cache_close(self, *, wait: bool = False) -> None: ...

    @overload
    def __get__(self, instance: None, owner: type[object], /) -> Self: ...

    @overload
    def __get__(
        self: "AsyncMemoized[Concatenate[S, Q], R_co]",
        instance: S,
        owner: type[S] | None = None,
        /,
    ) -> "AsyncMemoized[Q, R_co]": ...


class _SyncHooks(Protocol[P]):
    cache_invalidate: Callable[P, bool]


class _Close(Protocol):
    async def __call__(self, *, wait: bool = False) -> None: ...


class _AsyncWrapper(Generic[P, R]):
    def __init__(
        self,
        call: Callable[P, Coroutine[object, object, R]],
        invalidate: Callable[P, bool],
        clear: Callable[[], None],
        close: _Close,
    ) -> None:
        self._call = call
        self.cache_invalidate = invalidate
        self.cache_clear = clear
        self.cache_close = close

    def __call__(
        self, /, *args: P.args, **kwargs: P.kwargs
    ) -> Coroutine[object, object, R]:
        return self._call(*args, **kwargs)

    def __get__(
        self, instance: object | None, owner: type[object] | None = None
    ) -> object:
        if instance is None:
            return self
        call = cast(Callable[..., Coroutine[object, object, R]], self._call)
        invalidate = cast(Callable[..., bool], self.cache_invalidate)
        callback = partial(call, instance)
        invalidate_bound = partial(invalidate, instance)
        return _AsyncWrapper(
            callback, invalidate_bound, self.cache_clear, self.cache_close
        )


def memoize(
    *, max_entries: int = 128, ttl: timedelta | None = None
) -> Callable[[Callable[P, R]], Memoized[P, R]]:
    """Memoize a synchronous function by its hashable arguments."""
    validate_capacity(max_entries)
    duration = seconds(ttl)

    def decorate(function: Callable[P, R]) -> Memoized[P, R]:
        entries: MutableMapping[Hashable, R]
        if duration is None:
            entries = LRUCache(maxsize=max_entries)
        else:
            entries = TTLCache[Hashable, R, float](maxsize=max_entries, ttl=duration)
        wrapper = cached(entries, key=typedkey, info=False)
        memoized = wrapper(function)

        def invalidate(*args: P.args, **kwargs: P.kwargs) -> bool:
            name = typedkey(*args, **kwargs)
            return entries.pop(name, MISSING) is not MISSING

        hooks = cast(_SyncHooks[P], memoized)
        hooks.cache_invalidate = invalidate
        return cast(Memoized[P, R], memoized)

    return decorate


def memoize_async(
    *, max_entries: int = 128, ttl: timedelta | None = None
) -> Callable[[Callable[P, Coroutine[object, object, R]]], AsyncMemoized[P, R]]:
    """Memoize a coroutine and share concurrent calls with the same arguments."""
    validate_capacity(max_entries)
    duration = seconds(ttl)

    def decorate(
        function: Callable[P, Coroutine[object, object, R]],
    ) -> AsyncMemoized[P, R]:
        generations: LRUCache[Hashable, object] = LRUCache(maxsize=max_entries)

        def key(*args: P.args, **kwargs: P.kwargs) -> object:
            name = typedkey(*args, **kwargs)
            generation = generations.get(name)
            if generation is None:
                generation = object()
                generations[name] = generation
            return generation

        wrapper = alru_cache(maxsize=max_entries, ttl=duration, key=key)
        memoized = wrapper(function)
        invalidate = memoized.cache_invalidate
        clear = memoized.cache_clear

        def invalidate_generation(*args: P.args, **kwargs: P.kwargs) -> bool:
            invalidated = invalidate(*args, **kwargs)
            name = typedkey(*args, **kwargs)
            generations.pop(name, None)
            return invalidated

        def clear_generations() -> None:
            clear()
            generations.clear()

        call = cast(Callable[P, Coroutine[object, object, R]], memoized)
        decorated = _AsyncWrapper(
            call, invalidate_generation, clear_generations, memoized.cache_close
        )
        update_wrapper(decorated, function)
        return cast(AsyncMemoized[P, R], decorated)

    return decorate
