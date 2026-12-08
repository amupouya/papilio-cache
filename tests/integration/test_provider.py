import pytest


def test_provider_borrows_a_typed_cache_instance() -> None:
    pytest.importorskip("dishka")
    pytest.importorskip("cachetools")
    pytest.importorskip("async_lru")
    from dishka import make_container

    from papilio_cache.dishka import CacheProvider
    from papilio_cache.memory import MemoryCache

    memory = MemoryCache[int](8)
    container = make_container(CacheProvider(memory, provides=MemoryCache[int]))
    try:
        assert container.get(MemoryCache[int]) is memory
    finally:
        container.close()
