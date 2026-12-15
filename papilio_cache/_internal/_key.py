from collections.abc import Callable, Mapping
from hashlib import blake2b
from inspect import Parameter, signature
from math import isfinite
from string import Formatter
from typing import TypeAlias, cast
from uuid import UUID

_FORMATTER = Formatter()

Key = Callable[[tuple[object, ...], Mapping[str, object]], str]
KeyValue: TypeAlias = (
    "str | int | bool | float | bytes | UUID | None | tuple[KeyValue, ...]"
)


def _parts(value: object, /) -> str:
    kind = type(value)
    if kind is str:
        string = cast(str, value)
        return f"s{len(string)}:{string}"
    if kind is int:
        return f"i{cast(int, value):x};"
    if value is None:
        return "n"
    if kind is bool:
        return "b1" if value else "b0"
    if kind is bytes:
        return f"x{cast(bytes, value).hex()};"
    if kind is UUID:
        return f"u{cast(UUID, value).hex}"
    if kind is float and isfinite(cast(float, value)):
        return f"f{cast(float, value).hex()};"
    if kind is tuple:
        return "(" + "".join(map(_parts, cast(tuple[object, ...], value))) + ")"
    raise TypeError(f"Unsupported cache key type {kind.__name__}; pass a key.")


def encode_key(value: object, /) -> str:
    """Produce a stable, type-sensitive key from a public key value."""
    data = _parts(value).encode("utf-8", errors="surrogatepass")
    return blake2b(data, digest_size=16).hexdigest()


def receiver_offset(function: Callable[..., object], first: str | None, /) -> int:
    owner = function.__qualname__.rpartition(".")[0]
    return int(
        bool(owner) and not owner.endswith("<locals>") and first in {"self", "cls"}
    )


def automatic_key(function: Callable[..., object], /) -> Key:
    public = signature(function)
    parameters = tuple(public.parameters.values())
    receiver = receiver_offset(function, next(iter(public.parameters), None))
    positional = all(
        param.kind in (Parameter.POSITIONAL_ONLY, Parameter.POSITIONAL_OR_KEYWORD)
        for param in parameters
    )
    variadic_keywords = any(param.kind is Parameter.VAR_KEYWORD for param in parameters)
    prefix = f"call:{function.__module__}.{function.__qualname__}:"

    def render(args: tuple[object, ...], kwargs: Mapping[str, object]) -> str:
        if positional and not kwargs and len(args) == len(parameters):
            values = args[receiver:]
        else:
            bound = public.bind(*args, **kwargs)
            bound.apply_defaults()
            values = tuple(bound.arguments.values())[receiver:]
            if variadic_keywords:
                # The order of **kwargs is visible to the loader.
                extra = cast(dict[str, object], values[-1])
                values = (*values[:-1], tuple(extra.items()))
        return prefix + encode_key(values)

    return render


def _field(parameter: Parameter, index: int | None) -> Key:
    name = parameter.name
    keyword = parameter.kind is not Parameter.POSITIONAL_ONLY
    default: object = parameter.default

    def value(args: tuple[object, ...], kwargs: Mapping[str, object]) -> str:
        if index is not None and index < len(args):
            return str(args[index])
        if keyword and name in kwargs:
            return str(kwargs[name])
        if default is Parameter.empty:
            raise TypeError(f"Missing cache key argument {name!r}.")
        return str(default)

    return value


def key_for(template: str, function: Callable[..., object]) -> Key:
    """Resolve named placeholders once, without binding a signature on each call."""
    if not template:
        raise ValueError("Cache key must be nonempty.")
    if "{" not in template and "}" not in template:
        return lambda args, kwargs: template

    parameters = signature(function).parameters
    positional = {
        parameter.name: index
        for index, parameter in enumerate(parameters.values())
        if parameter.kind
        in (Parameter.POSITIONAL_ONLY, Parameter.POSITIONAL_OR_KEYWORD)
    }
    parts: list[tuple[str, Key | None]] = []
    for literal, name, spec, conversion in _FORMATTER.parse(template):
        if name is None:
            parts.append((literal, None))
            continue
        parameter = parameters.get(name)
        if (
            parameter is None
            or parameter.kind in (Parameter.VAR_POSITIONAL, Parameter.VAR_KEYWORD)
            or spec
            or conversion is not None
        ):
            raise ValueError(f"Invalid cache key placeholder {name!r}.")
        parts.append((literal, _field(parameter, positional.get(name))))

    def render(args: tuple[object, ...], kwargs: Mapping[str, object]) -> str:
        return "".join(
            literal if value is None else literal + value(args, kwargs)
            for literal, value in parts
        )

    return render
