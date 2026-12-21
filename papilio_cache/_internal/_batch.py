from collections.abc import Awaitable, Callable, Mapping, Sequence
from inspect import Parameter, Signature, signature
from typing import Any, Generic, TypeVar, cast

from ._key import receiver_offset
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


def batch_signature(load: Callable[..., object]) -> tuple[Signature, int]:
    """Locate the identifiers argument once, skipping the method receiver."""
    public = signature(load)
    members = public.parameters.values()
    parameters = tuple(members)
    first = parameters[0].name if parameters else None
    offset = receiver_offset(load, first)
    if len(parameters) <= offset or parameters[offset].kind not in (
        Parameter.POSITIONAL_ONLY,
        Parameter.POSITIONAL_OR_KEYWORD,
    ):
        raise TypeError("The batch loader needs a positional identifiers parameter.")
    return public, offset


def batch_loader(
    load: Callable[..., Awaitable[Any]],
    value: Callable[[Any], Any] | None,
    item_key: Callable[[Any], Any] | None,
) -> Callable[..., Awaitable[Mapping[Any, Any]]]:
    """Adapt selected rows to the mapping used by ordinary batch reads."""
    if value is None and item_key is None:
        return load

    async def fetch(*args: object, **kwargs: object) -> Mapping[Any, Any]:
        result = await load(*args, **kwargs)
        selected = result if value is None else value(result)
        if item_key is not None:
            return {item_key(row): row for row in selected}
        if not isinstance(selected, Mapping):
            raise TypeError("Pass item_key when selecting rows instead of a mapping.")
        return cast(Mapping[Any, Any], selected)

    return fetch
