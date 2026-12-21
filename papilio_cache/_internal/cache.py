from collections.abc import (
    Awaitable,
    Callable,
    Coroutine,
    Generator,
    Iterable,
    Mapping,
    Sequence,
)
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import timedelta
from functools import wraps
from typing import (
    TYPE_CHECKING,
    Any,
    ParamSpec,
    Protocol,
    TypeVar,
    cast,
    overload,
)

from ._batch import Batch, batch_loader, batch_signature
from ._decorators import DEFAULT
from ._key import KeyValue, automatic_key, encode_key, explicit_key
from ._missing import MISSING, Missing
from .backend import CacheBackend
from .redis.json import JsonCodec

if TYPE_CHECKING:
    from papilio_redis import Client, ClusterClient

    from .redis.cache import RedisCache
    from .redis.codec import Codec, TypedRedisCache

P = ParamSpec("P")
T = TypeVar("T")
K = TypeVar("K")
R = TypeVar("R")
Source = TypeVar("Source", contravariant=True)
Result = TypeVar("Result", covariant=True)


class _Transform(Protocol[Source, Result]):
    def __call__(
        self, function: Callable[P, Awaitable[Source]], /
    ) -> Callable[P, Coroutine[object, object, Result]]: ...


class _Decorator(Protocol):
    def __call__(
        self, function: Callable[P, Awaitable[T]], /
    ) -> Callable[P, Coroutine[object, object, T]]: ...


class _BatchDecorator(Protocol):
    def __call__(
        self, function: Callable[P, Awaitable[Mapping[K, T]]], /
    ) -> Callable[P, Coroutine[object, object, dict[K, T]]]: ...


class Cache:
    """Declare cache decorators without passing a client to feature modules."""

    def __init__(self) -> None:
        self._redis: RedisCache | None = None
        self._backend: ContextVar[CacheBackend | Missing | None] = ContextVar(
            "papilio_cache", default=MISSING
        )

    @contextmanager
    def bind(self, backend: CacheBackend | None, /) -> Generator[None]:
        """Select a running backend for this execution. None disables caching."""
        token = self._backend.set(backend)
        try:
            yield
        finally:
            self._backend.reset(token)

    def setup(
        self, client: "Client[bytes] | ClusterClient[bytes]", *, namespace: str = "app"
    ) -> None:
        """Bind once to the binary client owned by the application."""
        if self._redis is not None:
            raise RuntimeError("Cache is already configured.")
        try:
            from .redis.cache import RedisCache
        except ModuleNotFoundError as error:
            if error.name != "papilio_redis":
                raise
            raise ImportError(
                "Install papilio-cache[redis] to configure Redis."
            ) from error
        self._redis = RedisCache(client, namespace=namespace)

    @overload
    def cached(
        self, function: Callable[P, Awaitable[T]], /
    ) -> Callable[P, Coroutine[object, object, T]]: ...

    @overload
    def cached(
        self,
        /,
        *,
        key: str | Callable[..., KeyValue] | None = None,
        ttl: int | None = None,
        model: type[object] | None = None,
    ) -> _Decorator: ...

    @overload
    def cached(
        self,
        /,
        *,
        value: Callable[[R], T],
        key: str | Callable[..., KeyValue] | None = None,
        ttl: int | None = None,
        model: type[object] | None = None,
    ) -> _Transform[R, T]: ...

    @overload
    def cached(
        self,
        /,
        *,
        value: Callable[[R], T],
        build: Callable[[T], R],
        key: str | Callable[..., KeyValue] | None = None,
        ttl: int | None = None,
        model: type[object] | None = None,
    ) -> _Transform[R, R]: ...

    def cached(
        self,
        function: Callable[..., Awaitable[object]] | None = None,
        /,
        *,
        key: str | Callable[..., KeyValue] | None = None,
        ttl: int | None = None,
        model: type[object] | None = None,
        value: Callable[[Any], Any] | None = None,
        build: Callable[[Any], Any] | None = None,
    ) -> (
        Callable[..., Coroutine[object, object, object]]
        | _Decorator
        | _Transform[Any, Any]
    ):
        """Cache an async result by its arguments or a caller-supplied key."""
        if ttl is not None and ttl <= 0:
            raise ValueError("Cache TTL must be positive.")
        if build is not None and value is None:
            raise TypeError("Pass value when using build.")
        lifetime = DEFAULT if ttl is None else timedelta(seconds=ttl)

        def decorate(
            load: Callable[P, Awaitable[T]],
        ) -> Callable[P, Coroutine[object, object, T]]:
            selector = automatic_key(load) if key is None else explicit_key(key, load)
            legacy: TypedRedisCache[object] | None = None
            current = self._backend.get

            @wraps(load)
            async def wrapped(*args: P.args, **kwargs: P.kwargs) -> T:
                nonlocal legacy

                async def fetch() -> object:
                    result = await load(*args, **kwargs)
                    return result if value is None else value(result)

                backend = current()
                if backend is MISSING:
                    raw = self._configured()
                    if not isinstance(key, str):
                        raise RuntimeError(
                            "Bind a backend to use automatic or callable keys."
                        )
                    if legacy is None:
                        json_codec: object = JsonCodec(model or object)
                        codec = cast("Codec[object]", json_codec)
                        legacy = raw.with_codec(codec)
                    raw_key = selector(args, kwargs)
                    cache_key = cast(str, raw_key)
                    result = await legacy.remember(cache_key, fetch, ttl=lifetime)
                elif backend is None:
                    result = await fetch()
                else:
                    raw_key = selector(args, kwargs)
                    name = (
                        cast(str, raw_key)
                        if key is None
                        else "key:" + encode_key(raw_key)
                    )
                    result = await backend.remember(name, fetch, ttl=lifetime)
                return cast(T, result if build is None else build(result))

            return wrapped

        return decorate(function) if function is not None else decorate

    @overload
    def cache_many(
        self, *, key: Callable[..., KeyValue], ttl: int | None = None
    ) -> _BatchDecorator: ...

    @overload
    def cache_many(
        self,
        *,
        key: Callable[..., KeyValue],
        ttl: int | None = None,
        value: Callable[[R], Mapping[K, T]],
        build: None = None,
    ) -> _Transform[R, dict[K, T]]: ...

    @overload
    def cache_many(
        self,
        *,
        key: Callable[..., KeyValue],
        ttl: int | None = None,
        value: Callable[[R], Iterable[T]],
        item_key: Callable[[T], K],
        build: None = None,
    ) -> _Transform[R, dict[K, T]]: ...

    @overload
    def cache_many(
        self,
        *,
        key: Callable[..., KeyValue],
        ttl: int | None = None,
        item_key: Callable[[T], K],
    ) -> _Transform[Iterable[T], dict[K, T]]: ...

    @overload
    def cache_many(
        self,
        *,
        key: Callable[..., KeyValue],
        ttl: int | None = None,
        value: Callable[[R], Mapping[K, T] | Iterable[T]],
        item_key: Callable[[T], K] | None = None,
        build: Callable[[Sequence[K], dict[K, T]], R],
    ) -> _Transform[R, R]: ...

    def cache_many(
        self,
        *,
        key: Callable[..., KeyValue],
        ttl: int | None = None,
        value: Callable[[Any], Any] | None = None,
        item_key: Callable[[Any], Any] | None = None,
        build: Callable[..., Any] | None = None,
    ) -> _BatchDecorator | _Transform[Any, Any]:
        """Read a batch by explicit item keys and load the unique misses together."""
        if ttl is not None and ttl <= 0:
            raise ValueError("Cache TTL must be positive.")
        lifetime = DEFAULT if ttl is None else timedelta(seconds=ttl)

        def decorate(
            load: Callable[P, Awaitable[Any]],
        ) -> Callable[P, Coroutine[object, object, Any]]:
            public, offset = batch_signature(load)
            fetch = batch_loader(load, value, item_key)

            @wraps(load)
            async def wrapped(*args: P.args, **kwargs: P.kwargs) -> Any:
                positional: tuple[object, ...] = args
                keywords: Mapping[str, object] = kwargs
                if len(positional) <= offset:
                    bound = public.bind(*args, **kwargs)
                    bound.apply_defaults()
                    positional = cast(tuple[object, ...], bound.args)
                    keywords = cast(Mapping[str, object], bound.kwargs)
                items = cast(Sequence[Any], positional[offset])
                if not items:
                    return {} if build is None else build(items, {})
                head = positional[:offset]
                tail = positional[offset + 1 :]
                by_item = dict.fromkeys(items)
                unique = tuple(by_item)
                backend = self._bound()
                if backend is None:
                    loaded = await fetch(*head, unique, *tail, **keywords)
                    result = {item: loaded[item] for item in unique if item in loaded}
                else:
                    keys: dict[Any, str] = {}
                    for item in unique:
                        raw_key = key(*head, item, *tail, **keywords)
                        keys[item] = "key:" + encode_key(raw_key)
                    encoded_keys = keys.values()
                    selected = tuple(encoded_keys)
                    values = await backend.get_many(selected)
                    batch = Batch(keys, values)
                    if batch.missing:
                        loaded = await fetch(*head, batch.missing, *tail, **keywords)
                        writes = batch.fill(loaded)
                        if writes:
                            await backend.add_many(writes, ttl=lifetime)
                    result = batch.result()
                return result if build is None else build(items, result)

            return wrapped

        return decorate

    async def delete(self, key: KeyValue, /) -> bool:
        """Delete a caller-supplied key from the backend bound to this execution."""
        backend = self._bound()
        return (
            False if backend is None else await backend.delete("key:" + encode_key(key))
        )

    def invalidate(
        self,
        *,
        key: str | Callable[..., KeyValue] | None = None,
        from_result: Callable[[Any], KeyValue] | None = None,
    ) -> _Decorator:
        """Delete a key selected from the arguments or the successful result."""
        if (key is None) == (from_result is None):
            raise TypeError("Pass exactly one of key or from_result.")

        def decorate(
            function: Callable[P, Awaitable[T]],
        ) -> Callable[P, Coroutine[object, object, T]]:
            selector = explicit_key(key, function) if key is not None else None

            @wraps(function)
            async def wrapped(*args: P.args, **kwargs: P.kwargs) -> T:
                backend = self._backend.get()
                if backend is None:
                    return await function(*args, **kwargs)
                name = selector(args, kwargs) if selector is not None else None
                if backend is MISSING:
                    raw = self._configured()
                    if not isinstance(key, str) or not isinstance(name, str):
                        raise RuntimeError(
                            "Bind a backend to invalidate callable keys."
                        )
                    result = await function(*args, **kwargs)
                    await raw.delete(name)
                else:
                    result = await function(*args, **kwargs)
                    if from_result is not None:
                        name = from_result(result)
                    await backend.delete("key:" + encode_key(name))
                return result

            return wrapped

        return decorate

    def invalidate_many(
        self,
        *,
        keys: Callable[..., Iterable[KeyValue]] | None = None,
        from_result: Callable[[Any], Iterable[KeyValue]] | None = None,
    ) -> _Decorator:
        """Delete distinct keys after a successful operation on a bound backend."""
        if (keys is None) == (from_result is None):
            raise TypeError("Pass exactly one of keys or from_result.")

        def decorate(
            function: Callable[P, Awaitable[T]],
        ) -> Callable[P, Coroutine[object, object, T]]:
            @wraps(function)
            async def wrapped(*args: P.args, **kwargs: P.kwargs) -> T:
                backend = self._bound()
                result = await function(*args, **kwargs)
                if backend is None:
                    return result
                if from_result is not None:
                    selected = from_result(result)
                else:
                    assert keys is not None
                    selected = keys(*args, **kwargs)
                if isinstance(selected, (str, bytes)):
                    raise TypeError("Expected a collection of cache keys.")
                names = dict.fromkeys("key:" + encode_key(key) for key in selected)
                if not names:
                    return result

                # Older application backends only implement single-key deletion.
                delete_many = getattr(backend, "delete_many", None)
                if delete_many is None:
                    for name in names:
                        await backend.delete(name)
                else:
                    batch = list(names)
                    await delete_many(batch)
                return result

            return wrapped

        return decorate

    def _bound(self) -> CacheBackend | None:
        backend = self._backend.get()
        if backend is MISSING:
            raise RuntimeError("Bind a backend during application execution.")
        return backend

    def _configured(self) -> "RedisCache":
        if self._redis is None:
            raise RuntimeError("Bind a backend or call cache.setup(client) at startup.")
        return self._redis


cache = Cache()
