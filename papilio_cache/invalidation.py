"""Apply cache invalidations received from an application-owned transport."""

from ._internal.invalidation import Invalidation, LocalInvalidator

__all__ = ["Invalidation", "LocalInvalidator"]
