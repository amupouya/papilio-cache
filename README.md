<div align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/banner-dark.svg">
    <img src="assets/banner-light.svg" alt="Papilio Cache — typed memory, Redis, and layered caching" width="100%">
  </picture>
  <h1>Papilio Cache</h1>
  <p>
    <a href="CHANGELOG.md"><img alt="Development version 0.1.0.dev0" src="https://img.shields.io/badge/version-0.1.0.dev0-087F93"></a>
    <a href="https://github.com/amupouya/papilio-cache/actions/workflows/ci.yml"><img alt="CI on main" src="https://github.com/amupouya/papilio-cache/actions/workflows/ci.yml/badge.svg?branch=main&amp;event=push"></a>
    <a href="docs/README.md"><img alt="Python 3.11–3.14" src="https://img.shields.io/badge/Python-3.11%E2%80%933.14-3776AB?logo=python&amp;logoColor=white"></a>
    <a href="LICENSE"><img alt="MIT" src="https://img.shields.io/badge/license-MIT-7C3AED"></a>
  </p>
  <p><a href="#quickstart">Quickstart</a> · <a href="docs/README.md">Documentation</a> · <a href="benchmarks/README.md">Benchmarks</a> · <a href="CHANGELOG.md">Changelog</a> · <a href="README.fa.md">فارسی</a></p>
</div>

Cache in memory, share entries across workers with Redis, or combine both.
In a modular application, each feature declares its own cache keys and
decorators. The application supplies one Papilio Redis client at startup.
The base package does not depend on Redis or a web framework.

| Need | Use |
| --- | --- |
| Cache results in one process | [Memory cache and memoization](docs/memory-cache.md) |
| Share entries across workers | [Redis and Redis Cluster](docs/redis-cache.md) |
| Use a fast local tier over shared storage | [Layered cache](docs/layered-cache.md) |
| Cache results inside feature modules | [Cache decorators with Papilio Redis](docs/papilio-redis.md) |

## Quickstart

For this development preview, install the memory extra from the checkout.
After publication the equivalent command is `python -m pip install 'papilio-cache[memory]'`.

```sh
python -m pip install '.[memory]'
```

Save the following as `example.py` and run `python example.py`. It prints `42`.

```python
from datetime import timedelta

from papilio_cache.memory import MemoryCache

cache = MemoryCache[int](max_entries=100, ttl=timedelta(seconds=30))
cache.set("answer", 42)
print(cache.get("answer"))
```

For async services, the [modular Redis quickstart](docs/papilio-redis.md)
shows one-time startup setup, a cached read, and invalidation after a write.
Use [the Redis API](docs/redis-cache.md) for typed values and bulk commands.

## Performance

On local Redis, the single-key miss had **28% lower median latency** than
py-cachify 3.3.0. In the 32-key lookup with 16 misses, the grouped API made
one loader call instead of 16. The [benchmark report](benchmarks/README.md)
has the charts, raw measurements, and reproduction commands.

## Project

Powered by [Papilio Redis](https://github.com/amupouya/papilio-redis),
[cachetools](https://github.com/tkem/cachetools), and
[async-lru](https://github.com/aio-libs/async-lru).
See [Contributing](CONTRIBUTING.md) to run tests or make a change.

## License

[MIT](LICENSE)
