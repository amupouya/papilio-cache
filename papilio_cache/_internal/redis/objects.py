from collections.abc import Callable
from pickle import dumps, loads
from typing import cast

_OBJECT_PROTOCOL = 5


class ObjectCodec:
    """Restore importable Python classes from bytes written by trusted producers."""

    @staticmethod
    def encode(value: object, /) -> bytes:
        return dumps(value, _OBJECT_PROTOCOL)

    decode = staticmethod(cast(Callable[[bytes], object], loads))
