from collections.abc import Callable, Coroutine
from datetime import timedelta
from functools import wraps
from typing import TYPE_CHECKING, ParamSpec, TypeVar, cast, overload

from ._key import key_for
from .redis.json import JsonCodec

if TYPE_CHECKING:
    from papilio_redis import Client, ClusterClient

    from .redis.cache import RedisCache
    from .redis.codec import Codec, TypedRedisCache

P = ParamSpec("P")
T = TypeVar("T")


class Cache:
    """Declare cache decorators without passing a client to feature modules."""

    def __init__(self) -> None:
        self._redis: RedisCache | None = None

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
        self, *, key: str, ttl: int, model: None = None
    ) -> Callable[
        [Callable[P, Coroutine[object, object, T]]],
        Callable[P, Coroutine[object, object, T]],
    ]: ...

    @overload
    def cached(
        self,
        *,
        key: str,
        ttl: int,
        model: type[T],
    ) -> Callable[
        [Callable[P, Coroutine[object, object, T]]],
        Callable[P, Coroutine[object, object, T]],
    ]: ...

    def cached(
        self, *, key: str, ttl: int, model: type[T] | None = None
    ) -> Callable[
        [Callable[P, Coroutine[object, object, T]]],
        Callable[P, Coroutine[object, object, T]],
    ]:
        """Cache JSON-compatible results, or reconstruct an explicitly given model."""
        if ttl <= 0:
            raise ValueError("Cache TTL must be positive.")
        lifetime = timedelta(seconds=ttl)
        codec = (
            JsonCodec(model)
            if model is not None
            else cast("Codec[T]", JsonCodec(object))
        )

        def decorate(
            function: Callable[P, Coroutine[object, object, T]],
        ) -> Callable[P, Coroutine[object, object, T]]:
            make_key = key_for(key, function)
            values: TypedRedisCache[T] | None = None

            @wraps(function)
            async def wrapped(*args: P.args, **kwargs: P.kwargs) -> T:
                nonlocal values
                if values is None:
                    values = self._configured().with_codec(codec)
                name = make_key(args, kwargs)
                return await values.remember(
                    name, lambda: function(*args, **kwargs), ttl=lifetime
                )

            return wrapped

        return decorate

    def invalidate(
        self, *, key: str
    ) -> Callable[
        [Callable[P, Coroutine[object, object, T]]],
        Callable[P, Coroutine[object, object, T]],
    ]:
        """Delete the matching key after the decorated operation succeeds."""

        def decorate(
            function: Callable[P, Coroutine[object, object, T]],
        ) -> Callable[P, Coroutine[object, object, T]]:
            make_key = key_for(key, function)

            @wraps(function)
            async def wrapped(*args: P.args, **kwargs: P.kwargs) -> T:
                redis = self._configured()
                name = make_key(args, kwargs)
                result = await function(*args, **kwargs)
                await redis.delete(name)
                return result

            return wrapped

        return decorate

    def _configured(self) -> "RedisCache":
        if self._redis is None:
            raise RuntimeError("Call cache.setup(client) during application startup.")
        return self._redis


cache = Cache()
