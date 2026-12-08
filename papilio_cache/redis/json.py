"""Optional orjson codec for validated Redis values."""

from typing import Generic, TypeVar

import orjson
from pydantic import TypeAdapter

T = TypeVar("T")


class JsonCodec(Generic[T]):
    """Encode and validate values with one prepared Pydantic type adapter."""

    def __init__(self, model: type[T], /) -> None:
        self._adapter: TypeAdapter[T] = TypeAdapter(model)

    def encode(self, value: T, /) -> bytes:
        document = self._adapter.dump_python(value, mode="json", round_trip=True)
        return orjson.dumps(document)

    def decode(self, value: bytes, /) -> T:
        document = orjson.loads(value)
        return self._adapter.validate_python(document, by_name=True)
