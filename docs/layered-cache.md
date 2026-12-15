# Layered cache

```sh
python -m pip install 'papilio-cache[layered]'
```

Give each worker one layered cache. The application opens and closes the
shared Redis client. The layered cache creates and owns its bounded local
Memory cache.

```python
from datetime import timedelta

from papilio_redis import Client

from papilio_cache.layered import LayeredCache
from papilio_cache.redis import RedisCache


async def read_price(url: str) -> bytes | None:
    async with Client.from_url(url) as client:
        shared = RedisCache(client, namespace="pricing", ttl=timedelta(minutes=5))
        prices = LayeredCache(shared, max_entries=1024, local_ttl=timedelta(seconds=3))
        return await prices.get("price:42", default=None)
```

Use the same API with a `RedisCache.from_cluster(...)` or a typed view such
as `shared.with_codec(JsonCodec(Price))`. The latter also requires the
`redis-json` extra. The [async cache decorators](cache.md#cache-a-single-result-or-a-batch)
and optional [Dishka provider](cache.md#dishka) work with the layered cache.

## Reads and writes

A local hit avoids a Redis round trip and decoding. A local miss reads
the shared cache and stores the value if found. `get_many` reads unique
local misses together and preserves order, duplicates, and misses in the
result. `remember` uses the shared cache's loader. Each call to
`cache_many` loads only the keys missing from both caches.

`local_ttl` starts when a value is copied into Memory. An existing copy
can remain live until that deadline even if its Redis entry expires first.
The `ttl` on writes and loaders applies to the shared cache. Writes and
deletes discard the affected local copies, including when a shared
operation fails after applying some changes. Redis and codec errors
propagate to the caller.

## Invalidation between workers

Use `open_layered_cache(client, namespace=..., ttl=..., local_ttl=...,
max_entries=...)` for application-owned Redis connections. It manages one
subscription per worker, shares invalidation on writes and deletes, and
provides a backend for `cache.bind()`. Use the same namespace across workers
and delete the cache key through this backend after committing a source write.
The subscriber uses a connection from the existing client pool.

At startup call `prices.invalidator(namespace="pricing")` once if the app
has an invalidation subscriber. The local tier then becomes active after
the app calls `listener.connected()`. After a source write commits,
remove the shared cache entry and publish an event with the affected keys.

```python
from papilio_cache.invalidation import Invalidation

listener = prices.invalidator(namespace="pricing")

# Register these calls with the application's subscriber lifecycle.
listener.connected()
listener.apply(Invalidation("pricing", ("price:42",)))
listener.disconnected()
```

Connection changes clear Memory. A disconnected worker reads Redis
directly. A received invalidation prevents existing reads from refilling
Memory with an earlier value. Short local TTLs limit how long previously
copied values live if a message is missed. Use versioned keys when the
application must also guard against old loaders writing to Redis across
workers. The application owns the subscriber and event delivery.
