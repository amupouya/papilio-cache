"""Optional orjson codec for validated Redis values."""

from typing import Generic, TypeVar

T = TypeVar("T")


class JsonCodec(Generic[T]):
    """Encode and validate values with one prepared Pydantic type adapter."""

    def __init__(self, model: type[T], /) -> None:
        try:
            from orjson import dumps, loads
            from pydantic import TypeAdapter
        except ModuleNotFoundError as error:
            if error.name not in {"orjson", "pydantic"}:
                raise
            raise ImportError(
                "Install papilio-cache[redis-json] for JSON values."
            ) from error
        self._dumps = dumps
        self._loads = loads
        self._adapter: TypeAdapter[T] = TypeAdapter(model)

    def encode(self, value: T, /) -> bytes:
        document = self._adapter.dump_python(value, mode="json", round_trip=True)
        return self._dumps(document)

    def decode(self, value: bytes, /) -> T:
        document: object = self._loads(value)
        return self._adapter.validate_python(document, by_name=True)
