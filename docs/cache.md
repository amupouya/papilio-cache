# Cache

## Use one backend for the application

```python
from papilio_cache import cache
from papilio_cache.memory import AsyncMemoryCache


@cache.cached
async def read_name(account_id: int, *, revision: int = 0) -> str:
    return await load_name(account_id, revision)


async def main() -> None:
    backend = AsyncMemoryCache[object](max_entries=1024)
    with cache.bind(backend):
        print(await read_name(42))
```

Install `papilio-cache[memory]` for this example and bind the backend for each
application execution. `RedisCache.for_objects(...)` and
`open_layered_cache(...)` can back the same decorators. Pass `None` to disable
caching in a scope. The native object format keeps Python types and stored
state for importable classes. Restrict its Redis namespace to trusted writers.
Use a new namespace when deploying an incompatible model change.

Automatic keys use the function name and typed arguments, including defaults.
Use strings, integers, booleans, finite floats, bytes, UUIDs, `None` and tuples
of these values. The implicit receiver is omitted from method keys. When the
result depends on state such as a receiver's tenant, include that state in the
key explicitly. Keep authorization outside the cached read.

Pass `key=build_key` to call your own key builder. Its arguments are those
passed to the decorated function. To share entries between `cached`,
`cache_many` and invalidation, use the same explicit key values. Run
`await cache.delete(key)` after the source transaction commits.

For Papilio DB methods that only open a session to perform the read, put
`@cache.cached` above `@session`. The cache sees the caller-facing signature
and opens the session on a miss in the caller's task.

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

## Select values and invalidate keys

With `cache.bind(...)`, a single read and a batch can share entries even when
the functions return different shapes. The following example uses the memory
extra. The same decorators work with Redis and layered backends.

```python
from asyncio import run
from collections.abc import Sequence
from dataclasses import dataclass

from papilio_cache import cache
from papilio_cache.memory import AsyncMemoryCache


@dataclass
class Item:
    id: int


@dataclass
class Page:
    rows: list[Item]
    missing: list[int]


def key(i: int) -> str:
    return f"item:{i}"


def build(ids: Sequence[int], found: dict[int, Item]) -> Page:
    rows = [found[i] for i in ids if i in found]
    missing = [i for i in ids if i not in found]
    return Page(rows, missing)


@cache.cached(key=key)
async def read(i: int) -> Item:
    return Item(i)


@cache.cache_many(
    key=key, value=lambda page: page.rows, item_key=lambda row: row.id, build=build
)
async def read_many(ids: Sequence[int]) -> Page:
    print("Loading", list(ids))
    return Page([Item(i) for i in ids if i != 3], [])


@cache.invalidate_many(from_result=lambda rows: [key(row.id) for row in rows])
async def save() -> list[Item]:
    return [Item(2)]


async def main() -> None:
    backend = AsyncMemoryCache[object](max_entries=16)
    with cache.bind(backend):
        await read(1)
        page = await read_many([2, 1, 2, 3])  # Loading [2, 3]
        assert page == Page([Item(2), Item(1), Item(2)], [3])
        await save()
        await read_many([1, 2])  # Loading [2]


run(main())
```

- `value` selects what to cache on a miss. A single read with
  `@cache.cached(key=key, value=lambda result: result.item)` returns the item
  on both hits and misses. Pass `build=Envelope` to wrap it again.
- For a batch, select a mapping or supply `item_key` to index an iterable of
  rows by ID. The default result is a dictionary of found IDs. A batch
  `build` receives the original IDs and this dictionary, including on full
  hits, empty input and disabled caching. Only selected values are stored.
  Rebuild metadata that can be derived from these inputs. Unique per-call
  diagnostics from the loader are unavailable on hits.
- For arguments, use `@cache.invalidate(key=key)` or
  `@cache.invalidate_many(keys=lambda ids: [key(i) for i in ids])`.
  For returned values, pass `from_result` alone, for example
  `@cache.invalidate(from_result=lambda row: key(row.id))`.
  Deletion runs after success and preserves the operation's return value.
  Duplicate keys are removed once. Empty selections perform no deletion.
  Custom backends without `delete_many` use individual deletes.
- Place invalidation outside the transaction decorator so the commit completes
  first. If the write raises, cached values stay in place. If deletion fails,
  the exception propagates after the write has succeeded.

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
