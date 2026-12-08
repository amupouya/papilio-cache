from asyncio import Event, create_task, gather, run
from datetime import timedelta
from time import sleep
from typing import assert_type

import pytest

pytest.importorskip("cachetools")
pytest.importorskip("async_lru")

from papilio_cache.memory import memoize, memoize_async  # noqa: E402


def test_memoize_returns_typed_values_and_can_clear() -> None:
    calls = 0

    @memoize(max_entries=2)
    def lookup(value: int, *, fail: bool = False) -> int | None:
        nonlocal calls
        calls += 1
        if fail:
            raise ValueError("lookup failed")
        return None if value == 0 else calls

    assert assert_type(lookup(0), int | None) is None
    assert lookup(0) is None
    assert lookup(1) == 2
    assert lookup(True) == 3
    assert lookup(1) == 2
    assert calls == 3

    for _ in range(2):
        with pytest.raises(ValueError, match="lookup failed"):
            lookup(1, fail=True)
    assert calls == 5
    lookup.cache_clear()
    assert lookup(1) == 6


def test_memoize_sync_ttl() -> None:
    @memoize(max_entries=2, ttl=timedelta(milliseconds=10))
    def lookup() -> object:
        return object()

    first = lookup()
    sleep(0.02)
    assert lookup() is not first


def test_memoize_async_shares_work_and_invalidates() -> None:
    async def use_cache() -> None:
        started = Event()
        release = Event()
        calls: list[int] = []

        @memoize_async(max_entries=2)
        async def lookup(value: int, *, fail: bool = False) -> int:
            calls.append(value)
            started.set()
            if fail:
                raise ValueError("lookup failed")
            await release.wait()
            return value

        try:
            first = create_task(lookup(7))
            await started.wait()
            second = create_task(lookup(7))
            release.set()
            assert await gather(first, second) == [7, 7]
            assert calls == [7]
            assert assert_type(await lookup(7), int) == 7
            assert lookup.cache_invalidate(7)
            assert await lookup(7) == 7
            assert calls == [7, 7]
            for _ in range(2):
                with pytest.raises(ValueError, match="lookup failed"):
                    await lookup(9, fail=True)
            assert calls == [7, 7, 9, 9]
            lookup.cache_clear()
            assert await lookup(7) == 7
            assert calls == [7, 7, 9, 9, 7]
        finally:
            await lookup.cache_close()

    run(use_cache())


def test_bound_method_signatures_and_old_failure_after_invalidation() -> None:
    class Service:
        @memoize()
        def lookup(self, item: int) -> int:
            return item

        @memoize_async()
        async def lookup_async(self, item: int) -> int:
            return item

    async def check() -> None:
        service = Service()
        assert assert_type(service.lookup(7), int) == 7
        assert assert_type(await service.lookup_async(7), int) == 7
        assert service.lookup_async.cache_invalidate(7)
        await service.lookup_async.cache_close()

        started = Event()
        fail = Event()
        fresh_started = Event()
        finish = Event()
        calls = 0

        @memoize_async()
        async def lookup(item: int) -> int:
            nonlocal calls
            calls += 1
            if calls == 1:
                started.set()
                await fail.wait()
                raise ValueError("old result")
            fresh_started.set()
            await finish.wait()
            return item

        old = create_task(lookup(1))
        await started.wait()
        assert lookup.cache_invalidate(1)
        fresh = create_task(lookup(1))
        await fresh_started.wait()
        fail.set()
        with pytest.raises(ValueError, match="old result"):
            await old
        finish.set()
        assert await fresh == 1
        assert await lookup(1) == 1
        assert calls == 2
        await lookup.cache_close()

    run(check())
