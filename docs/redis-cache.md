# Redis cache

```sh
python -m pip install 'papilio-cache[redis]'
```

Create an async Redis client at application startup and pass it to the cache
or to the provider that constructs your service. The application owns the
client and closes it at shutdown.

```python
from datetime import timedelta

from redis.asyncio import Redis

from papilio_cache.redis import MISSING, RedisCache


async def use_cache(url: str) -> None:
    async with Redis.from_url(url, decode_responses=False) as client:
        cache = RedisCache(client, namespace="billing:v1", ttl=timedelta(minutes=5))
        await cache.set("count", b"0")
        count = await cache.get("count")
        assert count is not MISSING and count == b"0"
        assert not await cache.add("count", b"replacement")
        assert await cache.delete("count")
```

Use the same namespace in workers that share entries. The namespace is
length-prefixed internally, so nested names such as `billing` and
`billing:v1` remain independent. Cache values are raw bytes, including
`b""`.

- `get` returns the value, a supplied default, or `MISSING` for a miss.
  Connection and Redis command errors propagate to the caller.
- `set` replaces the value and deadline. Omitting `ttl` uses the cache
  default. Pass `None` to remove the key's deadline or a positive
  `timedelta` to override it. Redis expirations round up to a whole
  millisecond.
- `add` inserts only when a live key is absent. A single native Redis
  `SET` command applies the condition and optional expiration atomically.
- `delete` returns whether the key existed and removes it across workers
  using the same namespace.

## Batch operations

```python
await cache.set_many({"first": b"0", "second": b"1"})
values = await cache.get_many(["second", "unknown", "first", "second"])
assert values == [b"1", MISSING, b"0", b"1"]
assert await cache.delete_many(["first", "first"]) == 1
```

`get_many` uses one `MGET`. The output follows input order, including
duplicate keys and misses. Redis treats keys holding non-string values as
misses in `MGET`. `delete_many` sends one `DEL` and returns the number of
keys removed. Empty batches send no Redis commands.

`set_many` applies the same TTL to every value. It uses `MSET` for entries
without a deadline or a transactional pipeline of `SET` commands for a
finite TTL. Redis executes the queued writes together. An execution-time
error can leave successful writes applied. See
[Redis transaction errors](https://redis.io/docs/latest/develop/using-commands/transactions/#errors-inside-a-transaction).
`add_many` uses one pipeline of conditional `SET` commands and returns the
number of keys inserted.

## Typed JSON

```sh
python -m pip install 'papilio-cache[redis-json]'
```

```python
from pydantic import BaseModel

from papilio_cache.redis.json import JsonCodec


class Price(BaseModel):
    amount: int


prices = cache.with_codec(JsonCodec(Price))
await prices.set("price:42", Price(amount=1200))
assert await prices.get("price:42", None) == Price(amount=1200)
```

The codec uses orjson and a prepared Pydantic type adapter. Decode and
validation errors propagate. Use a namespace dedicated to that schema.
The typed cache also provides the [async cache decorators](cache.md#cache-a-single-result-or-a-batch).

## Redis Cluster

Build the cache from an application-owned async cluster client when keys
are distributed across Redis primaries.

```python
from redis.asyncio import RedisCluster

from papilio_cache.redis import RedisCache


async def read_prices(url: str) -> None:
    async with RedisCluster.from_url(url, decode_responses=False) as client:
        cache = RedisCache.from_cluster(client, namespace="billing:v1")
        await cache.set_many({"first": b"100", "second": b"200"})
        assert await cache.get_many(["second", "first"]) == [b"200", b"100"]
```

The cache keeps its normal key format, TTL, codec, and decorator APIs.
The cluster client groups `MGET`, `MSET`, and `DEL` by hash slot. Batches
of conditional or expiring writes use a cluster pipeline of individual
`SET` commands. Each command has its own atomicity. A failed operation
raises the native Redis error, and commands on other shards may already
have succeeded. See the [Redis Cluster specification](https://redis.io/docs/latest/operate/oss_and_stack/reference/cluster-spec/).

Use the [layered cache](layered-cache.md) to keep local copies of shared
Redis values in each worker.
