from asyncio import Event, create_task, current_task, run, sleep
from collections.abc import Sequence
from dataclasses import dataclass
from typing import assert_type

import pytest

from papilio_cache import Cache
from papilio_cache.memory import AsyncMemoryCache


@dataclass(frozen=True, slots=True)
class Item:
    id: int
    revision: int


def test_key_normalization_and_active_backend() -> None:
    cache = Cache()
    left = AsyncMemoryCache[object](max_entries=8)
    right = AsyncMemoryCache[object](max_entries=8)
    loads: list[object] = []

    class Reader:
        @cache.cached
        async def read(self, item: int | str | bool, *, revision: int = 0) -> object:
            loads.append(item)
            return object()

    reader = Reader()

    async def use_cache() -> None:
        with cache.bind(left):
            first = await reader.read(1)
            assert await reader.read(item=1, revision=0) is first
            assert await reader.read("1") is not first
            assert await reader.read(True) is not first
            assert await reader.read(1, revision=1) is not first
            with cache.bind(right):
                assert await reader.read(1) is not first
            with cache.bind(None):
                assert await reader.read(1) is not first
            assert await reader.read(1) is first

    run(use_cache())
    assert len(loads) == 6


def test_custom_keys_share_batch_hits_and_support_deletion() -> None:
    cache = Cache()
    backend = AsyncMemoryCache[object](max_entries=8)
    batches: list[list[int]] = []

    def key(item: int, revision: int = 0) -> tuple[str, int, int]:
        return "items", item, revision

    @cache.cached(key=key)
    async def item(item: int, revision: int = 0) -> Item:
        return Item(item, revision)

    async def load_items(ids: Sequence[int], revision: int = 0) -> dict[int, Item]:
        batches.append(list(ids))
        return {id_: Item(id_, revision) for id_ in ids}

    items = cache.cache_many(key=key)(load_items)

    def method_key(_: object, item: int, revision: int = 0) -> tuple[str, int, int]:
        return key(item, revision)

    class Reader:
        @cache.cache_many(key=method_key)
        async def items(self, ids: Sequence[int], revision: int = 0) -> dict[int, Item]:
            return await load_items(ids, revision)

    async def use_cache() -> None:
        with cache.bind(backend):
            assert assert_type(await item(1, 2), Item) == Item(1, 2)
            result = await items([2, 1, 2, 3], 2)
            assert list(result) == [2, 1, 3]
            assert await Reader().items(ids=[3, 1, 4], revision=2) == {
                3: Item(3, 2),
                1: Item(1, 2),
                4: Item(4, 2),
            }
            assert await item(2, 2) is result[2]
            assert await cache.delete(key(2, 2))
            assert await item(2, 2) is not result[2]

    run(use_cache())
    assert batches == [[2, 3], [4]]


def test_cancelled_owner_releases_waiter_to_load_in_its_own_task() -> None:
    cache = Cache()
    backend = AsyncMemoryCache[object](max_entries=8)
    owner_started, release = Event(), Event()
    tasks: list[object] = []

    @cache.cached
    async def read(identifier: int) -> int:
        tasks.append(current_task())
        if len(tasks) == 1:
            owner_started.set()
            await release.wait()
        return identifier

    async def use_cache() -> None:
        with cache.bind(backend):
            owner = create_task(read(1))
            await owner_started.wait()
            waiter = create_task(read(1))
            await sleep(0)
            owner.cancel()
            from asyncio import CancelledError

            with pytest.raises(CancelledError):
                await owner
            assert await waiter == 1
            assert await read(1) == 1
            assert tasks == [owner, waiter]

    run(use_cache())
