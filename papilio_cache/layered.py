"""A bounded local cache backed by a shared async Redis cache."""

from ._internal.layered import LayeredCache

__all__ = ["LayeredCache"]
