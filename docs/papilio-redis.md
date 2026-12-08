# Cache a module's result with Papilio Redis

Install the JSON decorator extra. It includes Papilio Redis.

```sh
python -m pip install 'papilio-cache[redis-json]'
```

With a local Redis running, save this as `example.py` and run `python example.py`.
It prints `0 0` and then `12`. The two `0` reads run the loader just once.

```python
import asyncio
from uuid import uuid4

from papilio_cache import cache
from papilio_redis import Client

# In a modular project these declarations live in inventory/queries.py
# and inventory/commands.py. Neither module needs to import the app.
inventory = {"X42": 0}
loads = 0


@cache.cached(key="inventory:stock:{sku}", ttl=30)
async def stock(sku: str) -> int:
    global loads
    loads += 1
    return inventory[sku]


@cache.invalidate(key="inventory:stock:{sku}")
async def update_stock(sku: str, units: int) -> None:
    inventory[sku] = units  # In an application, commit the source write here.


async def main() -> None:
    async with Client.from_url("redis://127.0.0.1:6379/0") as client:
        cache.setup(client, namespace=f"example:{uuid4().hex}")
        print(await stock("X42"), await stock(sku="X42"))
        assert loads == 1
        await update_stock("X42", 12)
        print(await stock("X42"))


asyncio.run(main())
```

Configure `cache.setup()` once per worker during startup. Pass the binary
client directly, including a `ClusterClient` if you use Redis Cluster.
The cache uses that client's pool. It never opens or closes another one.
Use the same namespace across workers that share values, and distinct
key prefixes per feature. Include all arguments that identify the result,
including tenant identity when applicable. Only parameters named in
the template are used. Dependencies such as a repository are not part of the key
unless explicitly included.

- `ttl` is a positive number of seconds. JSON values such as `None`, `False`,
  and `0` are hits. For a dataclass or Pydantic model, pass `model=Product`
  to reconstruct the concrete type. Use the same value shape for every
  producer of a key.
- Concurrent misses for one key in the same worker share an active loader.
  Other keys proceed independently. Different processes may still each
  run a loader. A conditional Redis write preserves a competing insert.
- A failed write does not invalidate. A loader failure is not stored. A
  cancellation can end one caller's wait without ending the shared loader.
  A loader must not depend on resources closed when that caller stops
  waiting. Invalidation is not atomic with the source commit.
- If one process hosts independent applications or test instances, use
  `Cache()` for an explicit separate decorator instance. For explicit
  reads, batches and custom codecs, use [RedisCache](redis-cache.md)
  from `papilio_cache.redis`.
