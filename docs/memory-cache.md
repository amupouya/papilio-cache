# Memory cache

```sh
python -m pip install 'papilio-cache[memory]'
```

Create one cache for the lifetime of the service that uses it. Its operations
are synchronous and can be called directly from an async function.

```python
from datetime import timedelta

from papilio_cache.memory import MISSING, MemoryCache

cache = MemoryCache[int](max_entries=128, ttl=timedelta(minutes=5))
cache.set("count", 0)
assert cache.get("count") == 0
assert cache.get("unknown") is MISSING
assert cache.get("unknown", default=0) == 0
```

- `set` stores a value and replaces its expiration deadline. Omitting `ttl`
  uses the cache default. Pass `ttl=None` to keep an entry until eviction or
  deletion, or a positive `timedelta` to set its own lifetime.
- `add` inserts only if a key has no live entry and returns whether insertion
  succeeded. `delete` returns whether it removed a live entry. `clear`
  removes all entries in that cache instance.
- The capacity counts entries. Expired entries are reclaimed before
  least-recently-used entries are evicted. The cache keeps Python values by
  reference, including `None`, `False`, and empty values.

## Batch operations

```python
cache.set_many({"first": 0, "second": 1})
values = cache.get_many(["second", "unknown", "first", "second"])
assert values == [1, MISSING, 0, 1]
assert cache.delete_many(["first", "first"]) == 1
```

`get_many` returns one value per input key and supports the same default as
`get`. `set_many` applies one TTL to the entries in mapping order. The
cache's capacity and eviction rules apply while writing the batch.
`add_many` inserts only missing entries and counts the insertions.
`delete_many` counts live entries removed. See the [cache decorator examples](cache.md#cache-a-single-result-or-a-batch).

## Memoize a function

Wrap a synchronous function using `memoize`. Use `memoize_async` for a
coroutine function. Each decorated function has its own cache and keeps its
original typed parameters and result.

```python
from datetime import timedelta

from papilio_cache.memory import memoize, memoize_async


@memoize(max_entries=32, ttl=timedelta(minutes=5))
def label(code: str) -> str:
    return code.upper()


@memoize_async(max_entries=128, ttl=timedelta(seconds=30))
async def country_code(name: str) -> str:
    return await fetch_country_code(name)
```

Arguments must be hashable. Pass every input that affects the result,
including application-level partition keys such as a tenant ID, in the
arguments. Results such as `None` are cached. Exceptions are propagated.
The async decorator shares in-flight work for matching arguments within
the same event loop. Both decorators expose `cache_clear()` and
`cache_invalidate(*args, **kwargs)`. To invalidate a synchronous method,
pass the instance explicitly to `Service.method.cache_invalidate`.
Use `await cache_close()` to close an async memoized function.

## Multiple workers

Create a separate instance in each process after that process starts. Each
instance is intended for access from one thread. To relay invalidation
across workers, publish the affected keys after the authoritative write
commits and subscribe in every process holding a copy.

```python
from papilio_cache.invalidation import Invalidation, LocalInvalidator

listener = LocalInvalidator(cache, namespace="billing")

# Call when the application's subscription becomes active.
listener.connected()
listener.apply(Invalidation("billing", ("count",)))

# Call when the application detects a lost subscription.
listener.disconnected()
```

The application owns the subscriber and its lifecycle. Use `listener.ready`
to bypass local cache reads and fills until the subscription is active.
Connecting and disconnecting both clear local entries and retire active
async single-key loads. A finite TTL bounds staleness after a missed event. When
a batch can overlap a write, use source-versioned keys if the application's
read contract requires protection from fills based on older data.
