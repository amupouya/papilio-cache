from asyncio import gather, run
from collections.abc import Iterator
from contextlib import ExitStack
from datetime import timedelta
from pathlib import Path
from shutil import which
from socket import create_connection, socket
from subprocess import STDOUT, Popen, TimeoutExpired
from subprocess import run as run_command
from time import monotonic, sleep
from uuid import uuid4

import pytest

pytest.importorskip("papilio_redis")

from papilio_redis import ClusterClient  # noqa: E402

from papilio_cache.redis import MISSING, RedisCache  # noqa: E402


def _free_ports(count: int) -> list[int]:
    with ExitStack() as stack:
        sockets = [stack.enter_context(socket()) for _ in range(count)]
        for sock in sockets:
            sock.bind(("127.0.0.1", 0))
        return [sock.getsockname()[1] for sock in sockets]


def _stop(server: Popen[bytes]) -> None:
    if server.poll() is None:
        server.terminate()
        try:
            server.wait(timeout=5)
        except TimeoutExpired:
            server.kill()
            server.wait(timeout=5)


def _wait_until_listening(port: int, log_path: Path) -> None:
    for _ in range(100):
        try:
            with create_connection(("127.0.0.1", port), timeout=0.1):
                return
        except OSError:
            sleep(0.025)
    pytest.fail(log_path.read_text(encoding="utf-8"))


def _wait_for_slots(cli: str, ports: list[int]) -> None:
    pending = set(ports)
    deadline = monotonic() + 8
    while pending and monotonic() < deadline:
        for port in tuple(pending):
            probe = run_command(
                [cli, "-h", "127.0.0.1", "-p", str(port), "CLUSTER", "INFO"],
                capture_output=True,
                text=True,
                timeout=1,
            )
            status = probe.stdout.splitlines()
            if "cluster_state:ok" in status and "cluster_slots_ok:16384" in status:
                pending.remove(port)
        if pending:
            sleep(0.05)
    assert not pending, f"Redis Cluster slots did not become ready on {sorted(pending)}"


@pytest.fixture(scope="module")
def cluster_port(tmp_path_factory: pytest.TempPathFactory) -> Iterator[int]:
    server, cli = which("redis-server"), which("redis-cli")
    if server is None or cli is None:
        pytest.skip("Install redis-server and redis-cli for live cluster tests.")

    ports = _free_ports(6)
    with ExitStack() as resources:
        for port, bus_port in zip(ports[:3], ports[3:]):
            directory = tmp_path_factory.mktemp("papilio-cluster")
            log_path = directory / "redis.log"
            log = resources.enter_context(log_path.open("wb"))
            process = Popen(
                [
                    server,
                    "--bind",
                    "127.0.0.1",
                    "--port",
                    str(port),
                    "--cluster-port",
                    str(bus_port),
                    "--cluster-enabled",
                    "yes",
                    "--cluster-config-file",
                    "nodes.conf",
                    "--dir",
                    str(directory),
                    "--save",
                    "",
                    "--appendonly",
                    "no",
                ],
                stdout=log,
                stderr=STDOUT,
            )
            resources.callback(_stop, process)
            _wait_until_listening(port, log_path)

        result = run_command(
            [
                cli,
                "--cluster",
                "create",
                *(f"127.0.0.1:{port}" for port in ports[:3]),
                "--cluster-yes",
            ],
            capture_output=True,
            text=True,
            timeout=25,
        )
        assert result.returncode == 0, result.stdout + result.stderr
        _wait_for_slots(cli, ports[:3])
        yield ports[0]


def test_cluster_cache_batches_across_primaries(cluster_port: int) -> None:
    async def use_cache() -> None:
        namespace = uuid4().hex
        url = f"redis://127.0.0.1:{cluster_port}"
        async with (
            ClusterClient.from_url(url) as client,
            ClusterClient.from_url(url) as second_client,
        ):
            assert await client.ping()
            assert await second_client.ping()
            cache = RedisCache.from_cluster(client, namespace=namespace)
            peer = RedisCache(second_client, namespace=namespace)
            keys_by_node: dict[str, str] = {}
            for index in range(100):
                key = str(index)
                node = client.native.get_node_from_key(
                    f"{len(namespace)}:{namespace}:{key}"
                )
                assert node is not None
                keys_by_node.setdefault(node.name, key)
            assert len(keys_by_node) == 3
            first, second, third = keys_by_node.values()

            assert await cache.get_many([]) == []
            await cache.set_many({first: b"", second: b"old"})
            assert await cache.get_many([second, first, third, second]) == [
                b"old",
                b"",
                MISSING,
                b"old",
            ]
            ttl = timedelta(seconds=30)
            added = await gather(
                cache.add_many({second: b"replacement", third: b"new"}, ttl=ttl),
                peer.add_many({second: b"other replacement", third: b"other"}, ttl=ttl),
            )
            assert sum(added) == 1
            assert await cache.get(second) == b"old"
            winner = b"new" if added[0] == 1 else b"other"
            assert await cache.get(third) == winner
            assert (
                0
                < await client.native.pttl(f"{len(namespace)}:{namespace}:{third}")
                <= 30_000
            )
            await cache.set_many(
                {first: b"left", second: b"right"}, ttl=timedelta(seconds=30)
            )
            assert await cache.get_many([first, second]) == [b"left", b"right"]
            assert await cache.delete(first)
            assert await cache.delete_many([first, second, second, third]) == 2
            assert await cache.get_many([first, second, third]) == [MISSING] * 3

    run(use_cache())


def test_papilio_redis_cluster_keeps_cross_slot_batch_order(cluster_port: int) -> None:
    async def use_cache() -> None:
        url = f"redis://127.0.0.1:{cluster_port}"
        async with ClusterClient.from_url(url) as client:
            cache = RedisCache(client, namespace=uuid4().hex)
            await cache.set_many({"{a}": b"left", "{b}": b"right"})
            assert await cache.get_many(["{b}", "{a}", "{b}"]) == [
                b"right",
                b"left",
                b"right",
            ]
            assert await cache.delete_many(["{a}", "{b}"]) == 2

    run(use_cache())
