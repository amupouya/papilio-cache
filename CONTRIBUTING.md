# Contributing to Papilio Cache

Use Python 3.11–3.14 and pip 25.1 or later. Run Redis cases against a
disposable installation of `redis-server` and `redis-cli`. The tests start
and stop their own standalone and Cluster processes unless configured to
use an explicit disposable standalone port.

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install --upgrade 'pip>=25.1'
python -m pip install --group dev '.[dishka,layered,redis-json]'
python -m ruff check .
python -m ruff format --check .
python -m pyright --pythonpath "$(command -v python)"
python -m pytest
python -m build
python -m twine check --strict dist/*
```

Exercise additions against a built wheel outside the checkout. Verify
resource ownership, actual cache hits and misses, value compatibility and
real service behavior. Scope unit tests to observable decisions rather than
private implementation details.

## Benchmark

Use an isolated Redis server with no application traffic. The
[benchmark directory](benchmarks/README.md) contains run commands,
recorded measurements, and the chart generator. Keep new results
alongside the workload and environment that produced them.

## Publishing

The first release uses a [PyPI pending publisher](https://docs.pypi.org/trusted-publishers/creating-a-project-through-oidc/)
for project `papilio-cache`, owner `amupouya`, repository `papilio-cache`,
workflow `ci.yml`, and environment `pypi`. Obtain release authorization,
verify `main`, and dispatch CI against the tag matching the approved version
with `publish=true`. Ordinary pushes and tag builds do not publish.
