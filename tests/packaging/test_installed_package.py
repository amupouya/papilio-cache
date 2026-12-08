from importlib.metadata import distribution
from pathlib import Path

import papilio_cache
from papilio_cache import MISSING


def test_base_wheel_is_typed_and_has_no_unconditional_dependencies() -> None:
    dist = distribution("papilio-cache")
    assert all("extra ==" in rule for rule in dist.requires or ())
    assert {"memory", "redis", "redis-json", "layered", "dishka"} <= set(
        dist.metadata.get_all("Provides-Extra") or ()
    )
    module_file = papilio_cache.__file__
    assert module_file is not None
    typed = Path(module_file).with_name("py.typed")
    assert typed.is_file()
    assert MISSING is papilio_cache.MISSING
