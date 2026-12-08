from asyncio import Task, create_task, current_task, shield
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Generic, TypeVar

T = TypeVar("T")


@dataclass(slots=True)
class _Flight(Generic[T]):
    task: Task[T] | None = None


class Flights(Generic[T]):
    """Share one async load per key on the application's event loop."""

    def __init__(self) -> None:
        self._running: dict[str, _Flight[T]] = {}

    async def run(
        self,
        key: str,
        load: Callable[[], Awaitable[T]],
        store: Callable[[T], Awaitable[T]],
        /,
    ) -> T:
        flight = self._running.get(key)
        if flight is not None:
            task = flight.task
            if task is None or task is current_task():
                raise RuntimeError("A cache loader cannot remember its own key.")
            return await shield(task)

        # Register before creating the task so eager task factories work too.
        flight = _Flight[T]()
        self._running[key] = flight

        async def perform() -> T:
            value = await load()
            if self._running.get(key) is flight:
                return await store(value)
            return value

        def finish(task: Task[T]) -> None:
            if self._running.get(key) is flight:
                del self._running[key]
            if not task.cancelled():
                task.exception()

        task = create_task(perform())
        flight.task = task
        task.add_done_callback(finish)
        return await shield(task)

    def invalidate(self, key: str) -> None:
        self._running.pop(key, None)

    def clear(self) -> None:
        self._running.clear()
