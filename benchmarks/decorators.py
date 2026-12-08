"""Compare single-key decorator latency and loader counts on Redis."""

import asyncio
from argparse import ArgumentParser
from collections.abc import Awaitable, Callable
from importlib.metadata import version
from math import ceil
from platform import python_version
from statistics import median
from time import perf_counter
from uuid import uuid4

from papilio_redis import Client
from py_cachify import cached, init_cachify

from papilio_cache import Cache

Read = Callable[[str], Awaitable[int]]
_CONCURRENCY = 32
_TTL = 60


async def sample(
    read: Read, case: str, *, start: int, rounds: int, width: int, hit: bool
) -> list[float]:
    times: list[float] = []
    for i in range(start, start + rounds):
        key = "hot" if hit else f"{case}:{i}"
        if case == "distinct":
            keys = [f"{key}:{j}" for j in range(width)]
        else:
            keys = [key] * width

        before = perf_counter()
        if width == 1:
            value = await read(key)
            elapsed = perf_counter() - before
            assert value == 42
        else:
            values = await asyncio.gather(*(read(item) for item in keys))
            elapsed = perf_counter() - before
            assert values == [42] * width
        times.append(elapsed * 1_000)
    return times


async def benchmark(url: str) -> None:
    counts = [0, 0]

    def loader(index: int) -> Callable[[str], Awaitable[int]]:
        async def load(key: str) -> int:
            counts[index] += 1
            if key.startswith(("same:", "distinct:")):
                await asyncio.sleep(0.010)
            return 42

        return load

    async with Client.from_url(url) as client:
        prefix = f"cache-bench:{uuid4().hex}"
        cache = Cache()
        cache.setup(client, namespace=f"{prefix}:papilio")
        init_cachify(async_client=client, prefix=f"{prefix}:cachify:")
        papilio = cache.cached(key="value:{key}", ttl=_TTL)(loader(0))
        cachify = cached(key="value:{key}", ttl=_TTL)(loader(1))
        readers = (papilio, cachify)
        names = ("papilio-cache", "py-cachify")
        print(
            f"Python {python_version()} | papilio-redis {version('papilio-redis')} "
            f"| py-cachify {version('py-cachify')}"
        )
        print(f"{'case':<10} {'library':<15} {'p50 ms':>8} {'p95 ms':>8} {'loads':>7}")
        for case, rounds, width, hit, loads_per_round in (
            ("hit", 1_200, 1, True, 0),
            ("miss", 1_200, 1, False, 1),
            ("hot-burst", 120, _CONCURRENCY, True, 0),
            ("same", 80, _CONCURRENCY, False, 1),
            ("distinct", 80, _CONCURRENCY, False, _CONCURRENCY),
        ):
            for read in readers:
                assert await read("hot") == 42
                await sample(read, case, start=-12, rounds=12, width=width, hit=hit)
            before = counts.copy()
            timings: tuple[list[float], list[float]] = ([], [])
            block = rounds // 4
            for iteration in range(4):
                order = (0, 1) if iteration % 2 == 0 else (1, 0)
                for index in order:
                    times = await sample(
                        readers[index],
                        case,
                        start=iteration * block,
                        rounds=block,
                        width=width,
                        hit=hit,
                    )
                    timings[index].extend(times)
            for index, name in enumerate(names):
                observed = counts[index] - before[index]
                times = timings[index]
                p50 = median(times)
                p95 = sorted(times)[ceil(0.95 * len(times)) - 1]
                print(f"{case:<10} {name:<15} {p50:8.3f} {p95:8.3f} {observed:7}")
                assert observed == loads_per_round * rounds, (case, name, observed)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("url", help="URL of an isolated Redis server")
    args = parser.parse_args()
    asyncio.run(benchmark(args.url))
