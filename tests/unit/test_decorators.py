from asyncio import CancelledError, Event, create_task, run, sleep
from collections.abc import Sequence
from typing import assert_type

import pytest

pytest.importorskip("cachetools")
pytest.importorskip("async_lru")

from papilio_cache.invalidation import Invalidation, LocalInvalidator  # noqa: E402
from papilio_cache.memory import MISSING, MemoryCache  # noqa: E402


def key(item: int) -> str:
    return f"price:{item}"


def test_memory_single_and_batch_decorators() -> None:
    prices = MemoryCache[int](16)
    calls: list[tuple[int, ...]] = []

    @prices.cached(key=key)
    def get_price(item: int) -> int:
        return item * 10

    @prices.cache_many(key=key)
    def get_prices(items: Sequence[int]) -> dict[int, int]:
        calls.append(tuple(items))
        return {item: item * 10 for item in reversed(items) if item != 9}

    assert get_price(1) == 10
    result = assert_type(get_prices([3, 1, 3, 2, 9]), dict[int, int])
    assert list(result.items()) == [(3, 30), (1, 10), (2, 20)]
    assert calls == [(3, 2, 9)]
    assert get_prices([]) == {}
    assert get_prices([2, 1]) == {2: 20, 1: 10}
    assert calls == [(3, 2, 9)]

    def change_key(item: int, value: int) -> str:
        return key(item)

    @prices.put(key=change_key)
    def change(item: int, value: int) -> int:
        return value

    @prices.put_many(key=key)
    def change_many() -> dict[int, int]:
        return {2: 200, 3: 300}

    @prices.invalidate(key=key)
    def fail(item: int) -> None:
        raise ValueError(f"failure for {item}")

    def remove_keys(items: Sequence[int]) -> tuple[str, ...]:
        return tuple(map(key, items))

    @prices.invalidate_many(keys=remove_keys)
    def remove(items: Sequence[int]) -> int:
        return len(items)

    assert change(1, 100) == 100
    assert change_many() == {2: 200, 3: 300}
    assert get_prices([1, 2, 3]) == {1: 100, 2: 200, 3: 300}
    with pytest.raises(ValueError, match="failure for 2"):
        fail(2)
    assert prices.get("price:2") == 200
    assert assert_type(remove([2, 3]), int) == 2
    assert prices.get_many(["price:1", "price:2", "price:3"]) == [
        100,
        MISSING,
        MISSING,
    ]


def test_memory_async_decorators_share_load_and_reject_an_invalidated_fill() -> None:
    async def use_cache() -> None:
        prices = MemoryCache[int](16)
        listener = LocalInvalidator(prices, namespace="product")
        listener.connected()
        started = Event()
        release = Event()
        calls = 0

        @prices.cached_async(key=key)
        async def get_price(item: int) -> int:
            nonlocal calls
            calls += 1
            value = calls
            if value == 1:
                started.set()
                await release.wait()
            return value * item

        first = create_task(get_price(7))
        await started.wait()
        follower = create_task(get_price(7))
        await sleep(0)
        first.cancel()
        with pytest.raises(CancelledError):
            await first
        assert listener.apply(Invalidation("other", ("price:7",))) == 0
        assert listener.apply(Invalidation("product", ("price:7",))) == 0
        assert await get_price(7) == 14
        release.set()
        assert await follower == 7
        assert await get_price(7) == 14
        assert calls == 2

        @prices.cache_many_async(key=key)
        async def get_prices(items: Sequence[int]) -> dict[int, int]:
            return {item: -item for item in items}

        @prices.invalidate_async(key=key)
        async def remove(item: int) -> int:
            return item

        assert await get_prices([7, 8, 8]) == {7: 14, 8: -8}
        assert await remove(8) == 8
        assert prices.get("price:8") is MISSING
        listener.disconnected()
        assert not listener.ready
        assert prices.get("price:7") is MISSING
        listener.connected()
        assert listener.ready

    run(use_cache())


def test_remember_keeps_loading_after_cancellation_and_retries_after_errors() -> None:
    async def use_cache() -> None:
        cache = MemoryCache[int](16)
        started = Event()
        release = Event()
        calls = 0

        async def wait() -> int:
            nonlocal calls
            calls += 1
            started.set()
            await release.wait()
            return 1

        async def fail() -> int:
            raise ValueError("load failed")

        async def load() -> int:
            return 7

        task = create_task(cache.remember_async("one", wait))
        await started.wait()
        assert await cache.remember_async("two", load) == 7
        task.cancel()
        with pytest.raises(CancelledError):
            await task
        release.set()
        assert await cache.remember_async("one", wait) == 1
        assert calls == 1
        assert cache.get("one") == 1

        with pytest.raises(ValueError, match="load failed"):
            await cache.remember_async("retry", fail)
        assert await cache.remember_async("retry", load) == 7

    run(use_cache())
