from __future__ import annotations

from asyncio import CancelledError, create_task, sleep
from collections.abc import AsyncGenerator, Mapping, Sequence
from contextlib import asynccontextmanager, suppress
from datetime import timedelta
from json import JSONDecodeError, dumps, loads
from typing import TYPE_CHECKING, Protocol, cast

from ..invalidation import Invalidation, LocalInvalidator
from ..layered import LayeredCache

if TYPE_CHECKING:
    from papilio_redis import Client, ClusterClient


class _Publisher(Protocol):
    async def publish(self, channel: str, message: str) -> int: ...


async def _listen(
    client: Client[bytes] | ClusterClient[bytes],
    channel: str,
    namespace: str,
    listener: LocalInvalidator,
) -> None:
    from papilio_redis.exceptions import ConnectionError, TimeoutError

    while True:
        try:
            async with client.pubsub() as subscription:
                await subscription.subscribe(channel)
                while True:
                    reply = cast(
                        "Mapping[str, object] | None",
                        await subscription.get_message(timeout=1),
                    )
                    if reply is None:
                        continue
                    if reply["type"] == "subscribe":
                        listener.connected()
                    elif reply["type"] == "message":
                        body = reply["data"]
                        if isinstance(body, bytes):
                            try:
                                keys: object = loads(body)
                            except (JSONDecodeError, UnicodeDecodeError):
                                continue
                            if isinstance(keys, list) and all(
                                isinstance(key, str) for key in cast(list[object], keys)
                            ):
                                names = tuple(cast(list[str], keys))
                                listener.apply(Invalidation(namespace, names))
        except (ConnectionError, TimeoutError):
            pass
        finally:
            listener.disconnected()
        await sleep(0.25)


@asynccontextmanager
async def open_layered_cache(
    client: Client[bytes] | ClusterClient[bytes],
    *,
    namespace: str,
    ttl: timedelta,
    local_ttl: timedelta,
    max_entries: int,
) -> AsyncGenerator[LayeredCache[object]]:
    """Share Python values with a local invalidation subscription."""
    from .cache import RedisCache

    channel = f"papilio-cache:invalidate:v1:{namespace}"
    publisher = cast(_Publisher, client.native)

    async def publish(keys: Sequence[str]) -> None:
        await publisher.publish(channel, dumps(list(keys), separators=(",", ":")))

    shared = RedisCache.for_objects(client, namespace=namespace, ttl=ttl)
    backend = LayeredCache(
        shared,
        max_entries=max_entries,
        local_ttl=local_ttl,
        publish_invalidation=publish,
    )
    listener = backend.invalidator(namespace=namespace)
    task = create_task(_listen(client, channel, namespace, listener))
    try:
        yield backend
    finally:
        task.cancel()
        with suppress(CancelledError):
            await task
