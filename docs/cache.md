# Cache

| How values are shared | Use |
| --- | --- |
| One process caches values by explicit key | [MemoryCache](memory-cache.md) |
| Workers share values by explicit key | [RedisCache](redis-cache.md) |
| Modules cache results without importing the app | [Cache decorators](papilio-redis.md) |
| Workers keep local copies of shared values | [LayeredCache](layered-cache.md) |
| One process caches the result of a function call | [Memoize a function](memory-cache.md#memoize-a-function) |

The stores use string keys. Give each service a cache instance at startup
and pass that instance to its callers. Memory operations are synchronous
and work directly in an async service. Redis operations await the
application-owned Redis client.

## Explicit keys

| Operation | Behavior |
| --- | --- |
| `get` | Read a live entry, or return the supplied default or `MISSING`. |
| `set` | Replace a value and its expiration deadline. |
| `add` | Write only if the key has no live entry, and report success. Redis uses one atomic SET. |
| `delete` | Remove the key and report whether it existed. |
| `get_many` | Return one value per input key, preserving order, duplicates, and misses. |
| `set_many` | Write a mapping of entries with one TTL. Memory applies its normal eviction rules. |
| `add_many` | Write entries only for missing keys and return the number inserted. |
| `delete_many` | Return the count of live keys removed. |

Omitting the TTL uses the cache's default. An explicit `None` stores the
entry without an expiration deadline. Memory's capacity can still evict it.
An expired key is a miss. Stored values such as `0`, `False`, and `None` in
Memory, or `b""` in Redis, remain hits. `MemoryCache.clear()` empties its
local instance.

## Cache a single result or a batch

```python
from collections.abc import Sequence
from datetime import timedelta

from papilio_cache.memory import MemoryCache

prices = MemoryCache[int](max_entries=256, ttl=timedelta(seconds=30))


def price_key(item_id: int) -> str:
    return f"price:{item_id}"


@prices.cached(key=price_key)
def price(item_id: int) -> int:
    return read_price(item_id)


@prices.cache_many(key=price_key)
def price_batch(item_ids: Sequence[int], /) -> dict[int, int]:
    return read_prices(item_ids)
```

The batch takes IDs as its first positional argument. It reads the keys
together and calls the loader once with the unique misses, in request order.
The result maps found IDs to values in request order. Missing IDs stay out of
the result and can be requested again. Empty and all-hit batches skip the
loader. An async batch uses one read and up to one conditional write and can
run concurrently with other batches.

On Memory, use the `_async` versions of the decorators for async functions.
On Redis, the same names without the suffix are async. Use a typed Redis
codec when the loader returns structured values.

For a direct single-key load, use `prices.remember(key, load)`. Memory also
has `remember_async`. Async calls to the same key on the same instance and
event loop share an active loader. A caller can cancel its wait while the
loader finishes. Use a loader whose resources can outlive the caller's wait.
Errors propagate and later calls can retry. A local write or delete retires
an active async single-key loader so its result cannot fill that local entry.
Redis uses a conditional insert to preserve a competing write. A batch
also uses conditional insertion and returns its own loaded values for misses.

## Function memoization

Use the synchronous or asynchronous decorator for a function whose
arguments identify its result. A hit returns the stored result. Exceptions
propagate and a later call can retry. Matching in-flight coroutine calls
share one execution in the same event loop. Each process owns its own
memoized values. See the [decorator examples and cleanup methods](memory-cache.md#memoize-a-function).

## Update or invalidate after a successful write

| One key | A batch | When the function succeeds |
| --- | --- | --- |
| `@prices.put(key=price_key)` | `@prices.put_many(key=price_key)` | Store the returned value or mapping of IDs to values. |
| `@prices.invalidate(key=price_key)` | `@prices.invalidate_many(keys=price_keys)` | Delete the selected key or sequence of keys. |

These decorators return the function's result. The single-key selectors and
the `invalidate_many` selector receive the function's arguments. The
`put_many` selector receives an ID from the returned mapping. Complete the
database commit inside the decorated call so cache changes follow the commit.
Function and cache errors propagate to the caller.

## Dishka

Install the extra and bind an existing cache as an application-scoped dependency.

```sh
python -m pip install 'papilio-cache[dishka,memory]'
```

```python
from dishka import make_container

from papilio_cache.dishka import CacheProvider
from papilio_cache.memory import MemoryCache

prices = MemoryCache[int](max_entries=256)
container = make_container(CacheProvider(prices, provides=MemoryCache[int]))
try:
    assert container.get(MemoryCache[int]) is prices
finally:
    container.close()
```

The same provider works with an async Dishka container and an existing Redis
cache. The application owns the Redis client's lifecycle.

See [Memory across workers](memory-cache.md#multiple-workers) and
[Redis client ownership and batch behavior](redis-cache.md).
