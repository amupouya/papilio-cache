from collections.abc import Callable
from functools import partial
from pickle import dumps, loads
from typing import cast


class ObjectCodec:
    """Restore importable Python classes from bytes written by trusted producers."""

    encode = staticmethod(cast(Callable[[object], bytes], partial(dumps, protocol=5)))
    decode = staticmethod(cast(Callable[[bytes], object], loads))
