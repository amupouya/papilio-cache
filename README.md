<div align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/amupouya/papilio-cache/main/assets/banner-dark.svg">
    <img src="https://raw.githubusercontent.com/amupouya/papilio-cache/main/assets/banner-light.svg" alt="Papilio Cache — typed memory, Redis, and layered caching" width="100%">
  </picture>
  <h1>Papilio Cache</h1>
  <p>Typed in-memory, Redis, and layered caching for modular Python applications.</p>
  <p>
    <a href="https://github.com/amupouya/papilio-cache/blob/main/CHANGELOG.md"><img alt="Repository version 0.1.2" src="https://img.shields.io/badge/version-0.1.2-087F93"></a>
    <a href="https://pypi.org/project/papilio-cache/"><img alt="Published version on PyPI" src="https://img.shields.io/pypi/v/papilio-cache?color=087F93"></a>
    <a href="https://github.com/amupouya/papilio-cache/actions/workflows/ci.yml"><img alt="CI status on main" src="https://github.com/amupouya/papilio-cache/actions/workflows/ci.yml/badge.svg?branch=main&amp;event=push"></a>
    <a href="https://t.me/papilio_framework"><img alt="Papilio Telegram channel" src="https://img.shields.io/badge/Telegram-Papilio-26A5E4?logo=telegram&amp;logoColor=white"></a>
    <a href="https://pypi.org/project/papilio-cache/"><img alt="Python 3.11–3.14" src="https://img.shields.io/badge/Python-3.11%E2%80%933.14-3776AB?logo=python&amp;logoColor=white"></a>
    <a href="https://github.com/amupouya/papilio-cache/blob/main/LICENSE"><img alt="MIT license" src="https://img.shields.io/badge/license-MIT-7C3AED"></a>
  </p>
  <p>
    <a href="https://github.com/amupouya/papilio-cache/blob/main/docs/README.md">Documentation</a> ·
    <a href="https://github.com/amupouya/papilio-cache/releases">Releases</a> ·
    <a href="https://github.com/amupouya/papilio-cache/blob/main/CHANGELOG.md">Changelog</a> ·
    <a href="#quickstart">Quickstart</a> ·
    <a href="https://github.com/amupouya/papilio-cache/blob/main/benchmarks/README.md">Benchmarks</a> ·
    <a href="https://github.com/amupouya/papilio-cache/blob/main/README.fa.md">فارسی</a>
  </p>
</div>

Cache in memory, share entries across workers with Redis, or combine both.
In a modular application, each feature declares its own cache keys and
decorators. The application supplies one Papilio Redis client at startup.
The base package does not depend on Redis or a web framework.

| Need | Use |
| --- | --- |
| Cache results in one process | [Memory cache and memoization](https://github.com/amupouya/papilio-cache/blob/main/docs/memory-cache.md) |
| Share entries across workers | [Redis and Redis Cluster](https://github.com/amupouya/papilio-cache/blob/main/docs/redis-cache.md) |
| Use a fast local tier over shared storage | [Layered cache](https://github.com/amupouya/papilio-cache/blob/main/docs/layered-cache.md) |
| Cache results inside feature modules | [Cache decorators with Papilio Redis](https://github.com/amupouya/papilio-cache/blob/main/docs/papilio-redis.md) |
| Cache selected rows and invalidate changed keys | [Result selectors and batch reads](https://github.com/amupouya/papilio-cache/blob/main/docs/cache.md#select-values-and-invalidate-keys) |

## Quickstart

Install the memory extra from PyPI. No Redis server is needed for this example.

```sh
python -m pip install 'papilio-cache[memory]'
```

Save the following as `example.py` and run `python example.py`. It prints `42`.

```python
from datetime import timedelta

from papilio_cache.memory import MemoryCache

cache = MemoryCache[int](max_entries=100, ttl=timedelta(seconds=30))
cache.set("answer", 42)
print(cache.get("answer"))
```

For async services, the [modular Redis quickstart](https://github.com/amupouya/papilio-cache/blob/main/docs/papilio-redis.md)
shows one-time startup setup, a cached read, and invalidation after a write.
Use [the Redis API](https://github.com/amupouya/papilio-cache/blob/main/docs/redis-cache.md) for typed values and bulk commands.

## Performance

On local Redis, the single-key miss had **28% lower median latency** than
py-cachify 3.3.0. In the 32-key lookup with 16 misses, the grouped API made
one loader call instead of 16. The [benchmark report](https://github.com/amupouya/papilio-cache/blob/main/benchmarks/README.md)
has the charts, raw measurements, and reproduction commands.

## Project

Powered by [Papilio Redis](https://pypi.org/project/papilio-redis/),
[cachetools](https://github.com/tkem/cachetools), and
[async-lru](https://github.com/aio-libs/async-lru).
See [Contributing](https://github.com/amupouya/papilio-cache/blob/main/CONTRIBUTING.md) to run tests or make a change.

## License

[MIT](https://github.com/amupouya/papilio-cache/blob/main/LICENSE)
