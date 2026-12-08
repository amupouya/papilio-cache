"""Verify and time grouped lookups and commands on a disposable Redis."""

import asyncio
from argparse import ArgumentParser
from collections.abc import Awaitable, Callable, Sequence
from datetime import timedelta
from math import ceil
from statistics import median
from time import perf_counter
from uuid import uuid4

from papilio_redis import Client
from py_cachify import cached, init_cachify

from papilio_cache import MISSING
from papilio_cache.redis import JsonCodec, RedisCache

_WIDTH = 32
_ROUNDS = 120
_TTL = timedelta(seconds=30)


async def compare(label: str, measure: Callable[[bool, int], Awaitable[float]]) -> None:
    samples: tuple[list[float], list[float]] = ([], [])
    for i in range(-10, _ROUNDS):
        order = (True, False) if i % 2 == 0 else (False, True)
        for grouped in order:
            elapsed = await measure(grouped, i)
            if i >= 0:
                samples[not grouped].append(elapsed)
    for kind, times in zip(("grouped", "individual"), samples):
        p50 = median(times)
        p95 = sorted(times)[ceil(0.95 * len(times)) - 1]
        print(f"{label:<19} {kind:<11} p50={p50:.3f} ms  p95={p95:.3f} ms")


async def commands(cache: RedisCache) -> None:
    keys = [str(i) for i in range(_WIDTH)]
    values = {key: key.encode() for key in keys}
    previous = dict.fromkeys(keys[: _WIDTH // 2], b"old")
    expected = list(values.values())

    async def read(grouped: bool, _: int) -> float:
        before = perf_counter()
        if grouped:
            result = await cache.get_many(keys)
        else:
            result = await asyncio.gather(*(cache.get(key) for key in keys))
        elapsed = (perf_counter() - before) * 1_000
        assert result == expected
        return elapsed

    async def write(grouped: bool, _: int) -> float:
        await cache.delete_many(keys)
        before = perf_counter()
        if grouped:
            await cache.set_many(values, ttl=_TTL)
        else:
            await asyncio.gather(
                *(cache.set(key, value, ttl=_TTL) for key, value in values.items())
            )
        elapsed = (perf_counter() - before) * 1_000
        assert await cache.get_many(keys) == expected
        return elapsed

    async def insert(grouped: bool, _: int) -> float:
        await cache.delete_many(keys)
        await cache.set_many(previous, ttl=_TTL)
        before = perf_counter()
        if grouped:
            inserted = await cache.add_many(values, ttl=_TTL)
        else:
            outcomes = await asyncio.gather(
                *(cache.add(key, value, ttl=_TTL) for key, value in values.items())
            )
            inserted = sum(outcomes)
        elapsed = (perf_counter() - before) * 1_000
        assert inserted == _WIDTH // 2
        assert await cache.get_many(keys) == [
            previous.get(key, values[key]) for key in keys
        ]
        return elapsed

    async def delete(grouped: bool, _: int) -> float:
        await cache.set_many(values, ttl=_TTL)
        before = perf_counter()
        if grouped:
            removed = await cache.delete_many(keys)
        else:
            outcomes = await asyncio.gather(*(cache.delete(key) for key in keys))
            removed = sum(outcomes)
        elapsed = (perf_counter() - before) * 1_000
        assert removed == _WIDTH
        assert await cache.get_many(keys) == [MISSING] * _WIDTH
        return elapsed

    await cache.set_many(values, ttl=_TTL)
    await compare("get_many", read)
    await compare("set_many", write)
    await compare("add_many", insert)
    await compare("delete_many", delete)


async def lookups(raw: RedisCache) -> None:
    codec = JsonCodec(int)
    cache = raw.with_codec(codec)
    calls = [0, 0]

    @cache.cache_many(key=str, ttl=_TTL)
    async def many(keys: Sequence[int]) -> dict[int, int]:
        calls[0] += 1
        return {key: key % 17 for key in keys}

    @cached(key="item:{key}", ttl=30)
    async def one(key: int) -> int:
        calls[1] += 1
        return key % 17

    async def lookup(grouped: bool, i: int, hits: int) -> float:
        group = (hits * 1_000 + i + 10) * _WIDTH
        keys = list(range(group, group + _WIDTH))
        expected = [key % 17 for key in keys]
        if grouped:
            await cache.set_many({str(key): key % 17 for key in keys[:hits]}, ttl=_TTL)
        else:
            await asyncio.gather(*(one(key) for key in keys[:hits]))
        index = not grouped
        before_calls = calls[index]
        before = perf_counter()
        if grouped:
            entries = await many(keys)
            elapsed = (perf_counter() - before) * 1_000
            assert list(entries) == keys
            assert list(entries.values()) == expected
            expected_calls = int(hits < _WIDTH)
        else:
            values = await asyncio.gather(*(one(key) for key in keys))
            elapsed = (perf_counter() - before) * 1_000
            assert values == expected
            expected_calls = _WIDTH - hits
        assert calls[index] - before_calls == expected_calls
        return elapsed

    for hits in (_WIDTH, _WIDTH // 2, 0):

        async def sample(grouped: bool, i: int, count: int = hits) -> float:
            return await lookup(grouped, i, count)

        await compare(f"lookup, {hits} hits", sample)


async def benchmark(url: str) -> None:
    prefix = f"cache-batch-bench:{uuid4().hex}"
    async with Client.from_url(url) as client:
        init_cachify(async_client=client, prefix=f"{prefix}:cachify:")
        raw = RedisCache(client, namespace=f"{prefix}:commands")
        grouped = RedisCache(client, namespace=f"{prefix}:grouped")
        await commands(raw)
        await lookups(grouped)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("url", help="URL of an isolated Redis server")
    args = parser.parse_args()
    asyncio.run(benchmark(args.url))
