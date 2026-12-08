from asyncio import Event, gather, run, timeout
from collections.abc import Callable
from dataclasses import dataclass
from typing import assert_type
from uuid import uuid4

import pytest

pytest.importorskip("papilio_redis")
pytest.importorskip("orjson")
pytest.importorskip("pydantic")

from papilio_redis import Client  # noqa: E402

from papilio_cache import Cache  # noqa: E402


@dataclass(frozen=True)
class Product:
    stock: int


def test_module_decorators_load_and_invalidate(
    redis_client: Callable[[], Client[bytes]],
) -> None:
    cache = Cache()
    product = Product(0)
    loads = 0

    @cache.cached(key="inventory:{sku}:{region}", ttl=30, model=Product)
    async def stock(sku: str, /, *, region: str = "eu") -> Product:
        nonlocal loads
        loads += 1
        return product

    @cache.invalidate(key="inventory:{sku}:{region}")
    async def update(sku: str, units: int, region: str = "eu") -> Product:
        nonlocal product
        if units < 0:
            raise ValueError("Invalid stock")
        product = Product(units)
        return product

    async def use_cache() -> None:
        with pytest.raises(RuntimeError, match="cache.setup"):
            await stock("42")

        async with redis_client() as client:
            cache.setup(client, namespace=uuid4().hex)
            assert assert_type(await stock("42"), Product) == Product(0)
            assert await stock("42", region="eu") == Product(0)
            with pytest.raises(ValueError, match="Invalid stock"):
                await update("42", -1)
            assert await stock("42") == Product(0)
            assert loads == 1
            assert await update("42", 2) == Product(2)
            assert await stock("42") == Product(2)
            assert loads == 2
            assert await client.ping()

    run(use_cache())


def test_concurrent_same_key_shares_a_load_but_other_keys_do_not_wait(
    redis_client: Callable[[], Client[bytes]],
) -> None:
    cache = Cache()
    started, release = Event(), Event()
    loads: list[str] = []

    @cache.cached(key="stock:{sku}", ttl=30)
    async def stock(sku: str) -> int:
        loads.append(sku)
        if sku == "a":
            started.set()
            await release.wait()
        return 0

    async def use_cache() -> None:
        async with redis_client() as client, timeout(5):
            cache.setup(client, namespace=uuid4().hex)
            pending = gather(*(stock(sku="a") for _ in range(32)))
            try:
                await started.wait()
                assert assert_type(await stock("b"), int) == 0
            finally:
                release.set()
                results = await pending
            assert results == [0] * 32
            assert await stock("a") == 0
            assert loads == ["a", "b"]

    run(use_cache())
