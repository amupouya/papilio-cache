from collections.abc import Mapping, Sequence
from typing import Generic, TypeVar

from ._missing import MISSING, Missing

K = TypeVar("K")
T = TypeVar("T")


class Batch(Generic[K, T]):
    """Track hits and missing identifiers for one grouped read."""

    def __init__(self, keys: dict[K, str], values: Sequence[T | Missing], /) -> None:
        self._keys = keys
        self._values: dict[K, T] = {}
        self.missing: list[K] = []
        for item, value in zip(keys, values):
            if value is MISSING:
                self.missing.append(item)
            else:
                self._values[item] = value

    def fill(self, source: Mapping[K, T], /) -> dict[str, T]:
        writes: dict[str, T] = {}
        for item in self.missing:
            if item in source:
                value = source[item]
                self._values[item] = value
                writes[self._keys[item]] = value
        return writes

    def result(self) -> dict[K, T]:
        return {item: self._values[item] for item in self._keys if item in self._values}
