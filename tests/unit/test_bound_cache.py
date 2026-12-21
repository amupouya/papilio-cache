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


@dataclass(frozen=True)
class Page:
    rows: list[Item]
    missing: list[int]


def test_value_converts_only_loaded_rows_to_an_ordered_dict() -> None:
    cache = Cache()
    backend = AsyncMemoryCache[object](max_entries=8)
    loads: list[list[int]] = []

    @cache.cache_many(value=lambda page: {row.id: row for row in page.rows})
    async def read(ids: Sequence[int]) -> Page:
        loads.append(list(ids))
        return Page([Item(i, 1) for i in reversed(ids) if i != 3], [])

    async def use_cache() -> None:
        with cache.bind(backend):
            assert await read([]) == {}
            assert await read([1]) == {1: Item(1, 1)}
            result = await read(ids=[2, 1, 3, 2])
            assert list(result) == [2, 1]
            assert await read([1, 2]) == {1: Item(1, 1), 2: Item(2, 1)}
            assert await read([3]) == {}
        with cache.bind(None):
            assert await read([1, 1]) == {1: Item(1, 1)}

    run(use_cache())
    assert loads == [[1], [2, 3], [3], [1]]


def test_default_batch_keys_include_the_loader_and_other_arguments() -> None:
    cache = Cache()
    backend = AsyncMemoryCache[object](max_entries=8)
    loads: list[tuple[int, ...]] = []

    @cache.cache_many()
    async def read(ids: Sequence[int], revision: int = 0) -> dict[int, int]:
        loads.append(tuple(ids))
        return {i: revision for i in ids}

    @cache.cache_many()
    async def other(ids: Sequence[int], revision: int = 0) -> dict[int, int]:
        return {i: revision + 10 for i in ids}

    async def use_cache() -> None:
        with cache.bind(backend):
            assert await read([1, 2]) == {1: 0, 2: 0}
            assert await read(ids=[2, 3], revision=0) == {2: 0, 3: 0}
            assert await read([1], 1) == {1: 1}
            assert await other([1]) == {1: 10}

    run(use_cache())
    assert loads == [(1, 2), (3,), (1,)]


def test_selected_values_share_keys_and_keep_falsy_hits() -> None:
    cache = Cache()
    backend = AsyncMemoryCache[object](max_entries=8)
    calls: list[int] = []

    def revision(item: Item) -> int:
        return item.revision

    @cache.cached(key="revision:{id_}", value=revision)
    async def read(id_: int) -> Item:
        calls.append(id_)
        return Item(id_, 0)

    def revisions(page: Page) -> dict[int, int]:
        return {row.id: row.revision for row in page.rows}

    def key(i: int) -> str:
        return f"revision:{i}"

    @cache.cache_many(key=key, value=revisions)
    async def read_many(ids: Sequence[int]) -> Page:
        calls.extend(ids)
        return Page([Item(i, 0) for i in ids], [])

    async def use_cache() -> None:
        with cache.bind(backend):
            assert assert_type(await read(1), int) == 0
            values = await read_many([1, 2])
            assert assert_type(values, dict[int, int]) == {1: 0, 2: 0}
            assert await read(2) == 0
        with cache.bind(None):
            assert await read(2) == 0

    run(use_cache())
    assert calls == [1, 2, 2]


def test_invalidation_only_runs_after_success() -> None:
    cache = Cache()
    backend = AsyncMemoryCache[object](max_entries=8)
    loads: list[int] = []

    @cache.cached(key="item:{id_}")
    async def read(id_: int) -> int:
        loads.append(id_)
        return id_

    @cache.invalidate(from_result=lambda row: f"item:{row.id}")
    async def save() -> Item:
        return Item(1, 0)

    def keys(ids: Sequence[int]) -> list[str]:
        return [f"item:{i}" for i in ids]

    @cache.invalidate_many(keys=keys)
    async def remove(ids: Sequence[int]) -> bool:
        if 0 in ids:
            raise ValueError("invalid")
        return True

    async def use_cache() -> None:
        with cache.bind(backend):
            await read(1)
            await read(2)
            with pytest.raises(ValueError, match="invalid"):
                await remove([1, 0])
            assert await read(1) == 1
            assert assert_type(await save(), Item) == Item(1, 0)
            await read(1)
            assert await remove([])
            assert await remove([2, 2])
            await read(1)
            await read(2)

    run(use_cache())
    assert loads == [1, 2, 1, 2]


def test_invalidation_requires_exactly_one_key_source() -> None:
    cache = Cache()
    with pytest.raises(TypeError, match="exactly one"):
        cache.invalidate()
    with pytest.raises(TypeError, match="exactly one"):
        cache.invalidate_many(keys=lambda: [], from_result=lambda result: [])


def test_failed_invalidation_keeps_cached_rows() -> None:
    cache = Cache()
    backend = AsyncMemoryCache[object](max_entries=4)
    loads: list[int] = []

    def key(i: int) -> int:
        return i

    def by_id(rows: list[Item]) -> dict[int, Item]:
        return {row.id: row for row in rows}

    @cache.cache_many(key=key, value=by_id)
    async def read(ids: Sequence[int]) -> list[Item]:
        loads.extend(ids)
        return [Item(i, 0) for i in ids]

    @cache.invalidate_many(from_result=lambda result: result)
    async def update() -> list[int]:
        raise ValueError("aborted")

    async def use_cache() -> None:
        with cache.bind(backend):
            assert assert_type(await read([1]), dict[int, Item]) == {1: Item(1, 0)}
            with pytest.raises(ValueError, match="aborted"):
                await update()
            assert await read([1]) == {1: Item(1, 0)}

    run(use_cache())
    assert loads == [1]
