from collections.abc import Callable, Iterator
from os import environ
from shutil import which
from socket import AF_UNIX, SOCK_STREAM, socket
from subprocess import STDOUT, Popen, TimeoutExpired
from time import monotonic
from time import sleep as wait
from typing import TYPE_CHECKING
from urllib.parse import quote

import pytest

if TYPE_CHECKING:
    from papilio_redis import Client


@pytest.fixture(scope="module")
def redis_client(
    tmp_path_factory: pytest.TempPathFactory,
) -> Iterator[Callable[[], "Client[bytes]"]]:
    from papilio_redis import Client

    configured_port = environ.get("PAPILIO_TEST_REDIS_PORT")
    if configured_port is not None:
        port = int(configured_port)
        yield lambda: Client.from_url(f"redis://127.0.0.1:{port}")
        return

    executable = which("redis-server")
    if executable is None:
        pytest.skip("Install redis-server or set PAPILIO_TEST_REDIS_PORT.")

    directory = tmp_path_factory.mktemp("papilio-redis")
    address = str(directory / "redis.sock")
    log_path = directory / "redis.log"
    command = [
        executable,
        "--port",
        "0",
        "--unixsocket",
        address,
        "--save",
        "",
        "--appendonly",
        "no",
        "--dir",
        str(directory),
    ]
    with (
        log_path.open("wb") as log,
        Popen(command, stdout=log, stderr=STDOUT) as server,
    ):
        try:
            deadline = monotonic() + 5.0
            while server.poll() is None and monotonic() < deadline:
                try:
                    with socket(AF_UNIX, SOCK_STREAM) as probe:
                        probe.connect(address)
                except OSError:
                    wait(0.01)
                else:
                    break
            else:
                pytest.fail(log_path.read_text(encoding="utf-8"))
            url = f"unix://{quote(address, safe='/')}"
            yield lambda: Client.from_url(url)
        finally:
            if server.poll() is None:
                server.terminate()
                try:
                    server.wait(timeout=5)
                except TimeoutExpired:
                    server.kill()
                    server.wait(timeout=5)
