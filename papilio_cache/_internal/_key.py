from collections.abc import Callable, Mapping
from inspect import Parameter, signature
from string import Formatter

_FORMATTER = Formatter()

Key = Callable[[tuple[object, ...], Mapping[str, object]], str]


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
