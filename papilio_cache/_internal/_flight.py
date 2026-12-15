from asyncio import (
    CancelledError,
    Future,
    Task,
    create_task,
    current_task,
    get_running_loop,
    shield,
)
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

        operation = perform()
        task = create_task(operation)
        flight.task = task
        task.add_done_callback(finish)
        return await shield(task)

    def invalidate(self, key: str) -> None:
        self._running.pop(key, None)

    def clear(self) -> None:
        self._running.clear()


@dataclass(slots=True)
class _OwnerFlight(Generic[T]):
    task: Task[object]
    outcome: Future[tuple[T] | BaseException | None]


class RequestFlights(Generic[T]):
    """Share a fill while its owner continues in the original request task."""

    def __init__(self) -> None:
        self._running: dict[str, _OwnerFlight[T]] = {}

    async def run(
        self,
        key: str,
        load: Callable[[], Awaitable[T]],
        store: Callable[[T], Awaitable[T]],
        /,
    ) -> T:
        owner = current_task()
        assert owner is not None
        while (active := self._running.get(key)) is not None:
            if active.task is owner:
                raise RuntimeError("A cache loader cannot remember its own key.")
            outcome = await shield(active.outcome)
            if isinstance(outcome, BaseException):
                raise outcome
            if outcome is not None:
                return outcome[0]

        future = get_running_loop().create_future()
        flight = _OwnerFlight[T](owner, future)
        self._running[key] = flight
        try:
            value = await load()
            if self._running.get(key) is flight:
                value = await store(value)
        except CancelledError:
            flight.outcome.set_result(None)
            raise
        except BaseException as error:
            flight.outcome.set_result(error)
            raise
        else:
            flight.outcome.set_result((value,))
            return value
        finally:
            if self._running.get(key) is flight:
                del self._running[key]

    def invalidate(self, key: str) -> None:
        self._running.pop(key, None)

    def clear(self) -> None:
        self._running.clear()
