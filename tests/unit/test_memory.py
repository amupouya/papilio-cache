from datetime import timedelta
from typing import assert_type

import pytest

pytest.importorskip("cachetools")
pytest.importorskip("async_lru")

from papilio_cache.memory import MISSING, MemoryCache, Missing  # noqa: E402


class Clock:
    now = 0.0

    def __call__(self) -> float:
        return self.now


def test_default_ttl_and_per_entry_deadlines() -> None:
    clock = Clock()
    cache = MemoryCache[bool | None](3, ttl=timedelta(seconds=2), clock=clock)
    cache.set("default", False)
    cache.set("persistent", None, ttl=None)
    cache.set("early", True, ttl=timedelta(seconds=1))
    clock.now = 1.0
    assert cache.get("early") is MISSING
    assert not cache.delete("early")
    assert cache.add("early", None)
    assert not cache.add("early", False)
    clock.now = 2.0
    assert cache.get("default") is MISSING
    assert cache.get("persistent", False) is None
    assert cache.get("early", False) is None
    cache.set("early", True, ttl=None)
    clock.now = 4.0
    assert cache.get("early") is True


def test_eviction_falsey_values_and_instance_isolation() -> None:
    cache = MemoryCache[int | str](2)
    other = MemoryCache[int | str](2)
    cache.set("zero", 0)
    cache.set("empty", "")
    assert cache.get("zero") == 0
    assert cache.get("empty") == ""
    assert other.get("zero") is MISSING
    assert cache.get("zero") == 0
    assert cache.add("third", 3)
    assert cache.get("empty", "fallback") == "fallback"
    assert cache.delete("zero")
    assert not cache.delete("zero")
    assert_type(cache.get("third"), int | str | Missing)
    assert_type(cache.get("third", ""), int | str)
    cache.clear()
    assert cache.get("third") is MISSING


def test_invalid_capacity_and_ttl() -> None:
    with pytest.raises(ValueError, match="capacity"):
        MemoryCache[int](0)
    with pytest.raises(ValueError, match="TTL"):
        MemoryCache[int](1, ttl=timedelta())
    cache = MemoryCache[int](1)
    cache.set("key", 0)
    with pytest.raises(ValueError, match="TTL"):
        cache.set("key", 1, ttl=timedelta(seconds=-1))
    assert cache.get("key") == 0


def test_batch_order_defaults_expiry_and_capacity() -> None:
    clock = Clock()
    cache = MemoryCache[int | None](2, clock=clock)
    cache.set_many({"evicted": 1, "first": 0, "last": None}, ttl=timedelta(seconds=1))
    keys = ["last", "evicted", "first", "last"]
    assert assert_type(cache.get_many(keys), list[int | None | Missing]) == [
        None,
        MISSING,
        0,
        None,
    ]
    assert assert_type(cache.get_many(keys, default=-1), list[int | None]) == [
        None,
        -1,
        0,
        None,
    ]
    assert cache.delete_many(["last", "last", "unknown"]) == 1
    clock.now = 1.0
    assert cache.delete_many(["first"]) == 0
    assert cache.get_many([]) == []
