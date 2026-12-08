<div align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/logo-dark.svg">
    <img src="assets/logo-light.svg" width="720" alt="Papilio Cache — Memory · Redis · Layered">
  </picture>
  <p>Typed memory, Redis, and layered caching for Python applications.</p>
  <p>
    <a href="CHANGELOG.md"><img alt="Development version 0.1.0.dev0" src="https://img.shields.io/badge/version-0.1.0.dev0-087F93"></a>
    <a href="https://github.com/amupouya/papilio-cache/actions/workflows/ci.yml"><img alt="CI on main" src="https://github.com/amupouya/papilio-cache/actions/workflows/ci.yml/badge.svg?branch=main&amp;event=push"></a>
    <a href="docs/README.md"><img alt="Python 3.11–3.14" src="https://img.shields.io/badge/Python-3.11%E2%80%933.14-3776AB?logo=python&amp;logoColor=white"></a>
    <a href="LICENSE"><img alt="MIT" src="https://img.shields.io/badge/license-MIT-7C3AED"></a>
  </p>
  <p><a href="docs/README.md">Documentation</a> · <a href="CHANGELOG.md">Changelog</a> · <a href="README.fa.md">فارسی</a></p>
</div>

# Papilio Cache

Choose local memory, a shared Redis cache, or both. Cache policy and typed
values stay with the feature using them. Your application owns shared
connections. The base import does not require Redis or a framework.

| Need | Use |
| --- | --- |
| Cache results in one process | [Memory cache and memoization](docs/memory-cache.md) |
| Share entries across workers | [Redis and Redis Cluster](docs/redis-cache.md) |
| Use a fast local tier over shared storage | [Layered cache](docs/layered-cache.md) |
| Reuse an existing connection | [Papilio Redis](docs/papilio-redis.md) |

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

Powered by [cachetools](https://github.com/tkem/cachetools),
[async-lru](https://github.com/aio-libs/async-lru), and [redis-py](https://github.com/redis/redis-py).
See the [contributor guide](CONTRIBUTING.md) to verify packages and live backends.

## License

[MIT](LICENSE)
