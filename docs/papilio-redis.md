# Use a Papilio Redis client

Pick the `redis` extra for a Redis cache. If your application uses both
Papilio Redis and caching, give the cache the native connection exposed by
the application-owned client. No second pool or client is needed.

```sh
python -m pip install 'papilio-cache[redis]' papilio-redis
```

With a local Redis running, save this as `example.py` and run `python example.py`.
It prints `b'42'`.

```python
import asyncio

from papilio_cache.redis import RedisCache
from papilio_redis import Client


async def main() -> None:
    async with Client.from_url("redis://127.0.0.1:6379/0") as client:
        cache = RedisCache(client.native, namespace="demo")
        await cache.set("answer", b"42")
        print(await cache.get("answer"))
        await cache.delete("answer")


asyncio.run(main())
```

Use a client in binary mode. For the native connection of a `ClusterClient`,
use `RedisCache.from_cluster(client.native, namespace="demo")`. The cache
borrows the connection. The application opens and closes it.
