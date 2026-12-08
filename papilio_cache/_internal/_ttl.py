from datetime import timedelta
from enum import Enum


class DefaultTTL(Enum):
    TOKEN = "default TTL"


_ZERO = timedelta(0)


def positive_ttl(ttl: timedelta) -> timedelta:
    if ttl <= _ZERO:
        raise ValueError("Cache TTL must be positive.")
    return ttl
