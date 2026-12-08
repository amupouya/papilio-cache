from datetime import timedelta

from .._internal._ttl import positive_ttl


def validate_capacity(max_entries: int) -> None:
    if max_entries < 1:
        raise ValueError("Cache capacity must be positive.")


def seconds(ttl: timedelta | None) -> float | None:
    if ttl is None:
        return None
    return positive_ttl(ttl).total_seconds()
