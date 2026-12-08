"""Apply cache invalidations received from an application-owned transport."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True, slots=True)
class Invalidation:
    """Keys invalidated in one application cache namespace."""

    namespace: str
    keys: tuple[str, ...]


class _LocalStore(Protocol):
    def clear(self) -> None: ...
    def delete_many(self, keys: Sequence[str]) -> int: ...


class LocalInvalidator:
    """Apply a subscriber's events to a local cache without owning its transport."""

    def __init__(self, cache: _LocalStore, *, namespace: str) -> None:
        if not namespace:
            raise ValueError("Cache invalidation namespace must be nonempty.")
        self._cache = cache
        self._namespace = namespace
        self._ready = False

    @property
    def ready(self) -> bool:
        """Whether the application subscriber is ready for local reads."""
        return self._ready

    def connected(self) -> None:
        """Clear local entries after the subscription becomes active."""
        self._cache.clear()
        self._ready = True

    def disconnected(self) -> None:
        """Clear local entries, including the right to fill from older loads."""
        self._ready = False
        self._cache.clear()

    def apply(self, event: Invalidation, /) -> int:
        """Delete the event's keys from this namespace and return the count."""
        if event.namespace != self._namespace:
            return 0
        return self._cache.delete_many(event.keys)


__all__ = ["Invalidation", "LocalInvalidator"]
