from enum import Enum
from typing import Final


class Missing(Enum):
    """The result of a lookup without a cached value or a default."""

    TOKEN = "missing"


MISSING: Final = Missing.TOKEN
