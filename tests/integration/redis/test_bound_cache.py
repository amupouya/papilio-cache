from asyncio import run, sleep, timeout
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import timedelta
from os import environ
from pathlib import Path
from typing import Protocol, TypedDict, cast
from uuid import uuid4

import pytest

pytest.importorskip("papilio_redis")

from papilio_redis import Client  # noqa: E402
from papilio_redis.exceptions import ConnectionError  # noqa: E402

from papilio_cache import Cache  # noqa: E402
from papilio_cache.layered import open_layered_cache  # noqa: E402
from papilio_cache.redis import RedisCache  # noqa: E402


class Plain:
    def __init__(self, value: int) -> None:
        self.value = value


@dataclass(frozen=True, slots=True)
class Record:
    value: int
    child: Plain


class _PubSubClients(Protocol):
    async def pubsub_numsub(self, channel: str) -> list[tuple[bytes, int]]: ...
    async def client_kill_filter(self, *, _type: str) -> int: ...


class _LayerOptions(TypedDict):
    namespace: str
    ttl: timedelta
    local_ttl: timedelta
    max_entries: int


def test_generic_redis_objects_across_instances(
    redis_client: Callable[[], Client[bytes]],
) -> None:
    cache = Cache()
    namespace = uuid4().hex
    loads = 0

    @cache.cached
    async def read(id_: int, /, *, revision: int = 0) -> Record | None:
        nonlocal loads
        loads += 1
        return Record(revision, Plain(id_)) if id_ else None

    async def use_cache() -> None:
        async with redis_client() as first, redis_client() as second:
            with cache.bind(RedisCache.for_objects(first, namespace=namespace)):
                original = await read(42, revision=2)
                assert original is not None
                assert await read(0) is None
            with cache.bind(RedisCache.for_objects(second, namespace=namespace)):
                value = await read(42, revision=2)
                assert isinstance(value, Record)
                assert value.value == 2 and type(value.child) is Plain
                assert value.child.value == 42
                assert await read(0) is None

    run(use_cache())
    assert loads == 2


def test_layered_invalidation_reaches_a_second_worker(
    redis_client: Callable[[], Client[bytes]],
) -> None:
    cache = Cache()
    namespace = uuid4().hex
    channel = f"papilio-cache:invalidate:v1:{namespace}"
    options: _LayerOptions = {
        "namespace": namespace,
        "ttl": timedelta(minutes=1),
        "local_ttl": timedelta(seconds=10),
        "max_entries": 16,
    }
    source = 1

    def key(item: int) -> tuple[str, int]:
        return "item", item

    @cache.cached(key=key)
    async def read(item: int) -> int:
        return source + item

    @cache.cache_many(key=key)
    async def read_many(items: Sequence[int]) -> dict[int, int]:
        return {item: source + item for item in items}

    async def use_cache() -> None:
        nonlocal source
        async with (
            redis_client() as first,
            redis_client() as second,
            open_layered_cache(first, **options) as left,
            open_layered_cache(second, **options) as right,
            timeout(4),
        ):
            native = cast(_PubSubClients, first.native)
            while (await native.pubsub_numsub(channel))[0][1] != 2:
                await sleep(0.01)
            with cache.bind(left):
                assert await read(42) == 43
            with cache.bind(right):
                assert await read_many([42, 43]) == {42: 43, 43: 44}
            source = 2
            with cache.bind(left):
                assert await cache.delete(key(42))
            with cache.bind(right):
                while await read(42) == 43:
                    await sleep(0.01)
                assert await read(42) == 44
                assert await read(43) == 44

            if "PAPILIO_TEST_REDIS_PORT" not in environ:
                shared = RedisCache.for_objects(first, namespace=namespace)
                await shared.set("reconnect", 1)
                assert await right.get("reconnect") == 1
                assert await native.client_kill_filter(_type="pubsub") == 2
                await shared.set("reconnect", 2)
                while await right.get("reconnect") == 1:
                    await sleep(0.01)
                assert await right.get("reconnect") == 2

    run(use_cache())


def test_redis_outage_bypasses_reads_and_reports_failed_invalidation(
    tmp_path: Path,
) -> None:
    cache = Cache()
    calls = 0

    @cache.cached(key=lambda: "item")
    async def read() -> None:
        nonlocal calls
        calls += 1

    async def use_cache() -> None:
        async with Client.from_url(f"unix://{tmp_path / 'absent.sock'}") as client:
            with cache.bind(RedisCache.for_objects(client, namespace="test")):
                assert await read() is None
                assert calls == 1
                with pytest.raises(ConnectionError):
                    await cache.delete("item")

    run(use_cache())


def test_selected_rows_and_result_invalidation_across_redis_clients(
    redis_client: Callable[[], Client[bytes]],
) -> None:
    cache = Cache()
    namespace = uuid4().hex
    loads: list[list[int]] = []

    def key(i: int) -> tuple[str, int]:
        return "item", i

    def select(record: Record) -> int:
        return record.value

    def build(value: int) -> Record:
        return Record(value, Plain(value))

    @cache.cached(key=key, value=select, build=build)
    async def read(i: int) -> Record:
        loads.append([i])
        return build(i)

    @cache.cache_many(key=key)
    async def read_many(ids: Sequence[int]) -> dict[int, int]:
        loads.append(list(ids))
        return {i: i for i in ids}

    def changed(rows: list[Record]) -> list[tuple[str, int]]:
        return [key(row.value) for row in rows]

    @cache.invalidate_many(from_result=changed)
    async def update() -> list[Record]:
        return [build(1), build(3), build(3)]

    async def use_cache() -> None:
        async with redis_client() as first, redis_client() as second:
            left = RedisCache.for_objects(first, namespace=namespace)
            right = RedisCache.for_objects(second, namespace=namespace)
            with cache.bind(left):
                assert (await read(1)).value == 1
            with cache.bind(right):
                assert await read_many([1, 2, 3]) == {1: 1, 2: 2, 3: 3}
                assert (await read(2)).child.value == 2
                assert len(await update()) == 3
            with cache.bind(left):
                assert await read_many([1, 2, 3]) == {1: 1, 2: 2, 3: 3}

    run(use_cache())
    assert loads == [[1], [2, 3], [1, 3]]
