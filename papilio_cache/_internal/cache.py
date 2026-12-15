from collections.abc import Awaitable, Callable, Coroutine, Generator, Mapping, Sequence
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import timedelta
from functools import wraps
from inspect import Parameter, signature
from typing import (
    TYPE_CHECKING,
    ParamSpec,
    Protocol,
    TypeVar,
    cast,
    overload,
)

from ._batch import Batch
from ._decorators import DEFAULT
from ._key import KeyValue, automatic_key, encode_key, key_for, receiver_offset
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

    def cached(
        self,
        function: Callable[..., Awaitable[object]] | None = None,
        /,
        *,
        key: str | Callable[..., KeyValue] | None = None,
        ttl: int | None = None,
        model: type[object] | None = None,
    ) -> Callable[..., Coroutine[object, object, object]] | _Decorator:
        """Cache an async result by its arguments or a caller-supplied key."""
        if ttl is not None and ttl <= 0:
            raise ValueError("Cache TTL must be positive.")
        lifetime = DEFAULT if ttl is None else timedelta(seconds=ttl)

        def decorate(
            load: Callable[P, Awaitable[T]],
        ) -> Callable[P, Coroutine[object, object, T]]:
            template = key_for(key, load) if isinstance(key, str) else None
            if key is not None and not isinstance(key, str):
                builder = key

                def managed_key(*args: P.args, **kwargs: P.kwargs) -> str:
                    raw_key = builder(*args, **kwargs)
                    return "key:" + encode_key(raw_key)
            elif template is not None:

                def managed_key(*args: P.args, **kwargs: P.kwargs) -> str:
                    raw_key = template(args, kwargs)
                    return "key:" + encode_key(raw_key)
            else:
                automatic = automatic_key(load)

                def managed_key(*args: P.args, **kwargs: P.kwargs) -> str:
                    return automatic(args, kwargs)

            legacy: TypedRedisCache[T] | None = None
            current = self._backend.get

            @wraps(load)
            async def wrapped(*args: P.args, **kwargs: P.kwargs) -> T:
                nonlocal legacy
                backend = current()
                if backend is MISSING:
                    raw = self._configured()
                    if template is None:
                        raise RuntimeError(
                            "Bind a backend to use automatic or callable keys."
                        )
                    if legacy is None:
                        json_codec: object = JsonCodec(model or object)
                        codec = cast("Codec[T]", json_codec)
                        legacy = raw.with_codec(codec)
                    cache_key = template(args, kwargs)
                    return await legacy.remember(
                        cache_key, lambda: load(*args, **kwargs), ttl=lifetime
                    )
                if backend is None:
                    return await load(*args, **kwargs)
                name = managed_key(*args, **kwargs)
                result = await backend.remember(
                    name, lambda: load(*args, **kwargs), ttl=lifetime
                )
                return cast(T, result)

            return wrapped

        return decorate(function) if function is not None else decorate

    def cache_many(
        self,
        *,
        key: Callable[..., KeyValue],
        ttl: int | None = None,
    ) -> _BatchDecorator:
        """Read a batch by explicit item keys and load the unique misses together."""
        if ttl is not None and ttl <= 0:
            raise ValueError("Cache TTL must be positive.")
        lifetime = DEFAULT if ttl is None else timedelta(seconds=ttl)

        def decorate(
            load: Callable[P, Awaitable[Mapping[K, T]]],
        ) -> Callable[P, Coroutine[object, object, dict[K, T]]]:
            public = signature(load)
            members = public.parameters.values()
            parameters = tuple(members)
            iterator = iter(public.parameters)
            first = next(iterator, None)
            offset = receiver_offset(load, first)
            if len(parameters) <= offset or parameters[offset].kind not in (
                Parameter.POSITIONAL_ONLY,
                Parameter.POSITIONAL_OR_KEYWORD,
            ):
                raise TypeError(
                    "The batch loader needs a positional identifiers parameter."
                )
            loader: Callable[..., Awaitable[Mapping[K, T]]] = load

            @wraps(load)
            async def wrapped(*args: P.args, **kwargs: P.kwargs) -> dict[K, T]:
                positional: tuple[object, ...] = args
                keywords: Mapping[str, object] = kwargs
                if len(positional) <= offset:
                    bound = public.bind(*args, **kwargs)
                    bound.apply_defaults()
                    positional = cast(tuple[object, ...], bound.args)
                    keywords = cast(Mapping[str, object], bound.kwargs)
                items = cast(Sequence[K], positional[offset])
                if not items:
                    return {}
                head = positional[:offset]
                tail = positional[offset + 1 :]
                by_item = dict.fromkeys(items)
                unique = tuple(by_item)
                backend = self._bound()
                if backend is None:
                    loaded = await loader(*head, unique, *tail, **keywords)
                    return {item: loaded[item] for item in unique if item in loaded}
                keys: dict[K, str] = {}
                for item in unique:
                    raw_key = key(*head, item, *tail, **keywords)
                    keys[item] = "key:" + encode_key(raw_key)
                encoded_keys = keys.values()
                selected = tuple(encoded_keys)
                values = await backend.get_many(selected)
                batch = Batch(keys, values)
                if batch.missing:
                    loaded = await loader(*head, batch.missing, *tail, **keywords)
                    writes = batch.fill(loaded)
                    if writes:
                        await backend.add_many(writes, ttl=lifetime)
                result = batch.result()
                return cast("dict[K, T]", result)

            return wrapped

        return decorate

    async def delete(self, key: KeyValue, /) -> bool:
        """Delete a caller-supplied key from the backend bound to this execution."""
        backend = self._bound()
        return (
            False if backend is None else await backend.delete("key:" + encode_key(key))
        )

    def invalidate(
        self, *, key: str | Callable[P, KeyValue]
    ) -> Callable[
        [Callable[P, Awaitable[T]]],
        Callable[P, Coroutine[object, object, T]],
    ]:
        """Delete the matching key after the decorated operation succeeds."""

        def decorate(
            function: Callable[P, Awaitable[T]],
        ) -> Callable[P, Coroutine[object, object, T]]:
            template = key_for(key, function) if isinstance(key, str) else None

            @wraps(function)
            async def wrapped(*args: P.args, **kwargs: P.kwargs) -> T:
                backend = self._backend.get()
                if backend is None:
                    return await function(*args, **kwargs)
                name = key if isinstance(key, str) else key(*args, **kwargs)
                if template is not None:
                    name = template(args, kwargs)
                if backend is MISSING:
                    raw = self._configured()
                    if not isinstance(name, str) or template is None:
                        raise RuntimeError(
                            "Bind a backend to invalidate callable keys."
                        )
                    result = await function(*args, **kwargs)
                    await raw.delete(name)
                else:
                    result = await function(*args, **kwargs)
                    await backend.delete("key:" + encode_key(name))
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
