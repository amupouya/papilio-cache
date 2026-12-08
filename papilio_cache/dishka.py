"""Optional Dishka binding for application-owned caches."""

from typing import TypeVar

from dishka import Provider, Scope

T = TypeVar("T")


class CacheProvider(Provider):
    """Provide an existing cache under its explicit type at application scope."""

    def __init__(
        self,
        cache: T,
        /,
        *,
        provides: type[T],
        component: str | None = None,
    ) -> None:
        super().__init__(scope=Scope.APP, component=component)
        self.provide(lambda: cache, provides=provides)


__all__ = ["CacheProvider"]
