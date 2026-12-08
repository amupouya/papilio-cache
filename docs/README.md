# Papilio Cache documentation

Start with [the library quickstart](../README.md#quickstart). Each guide
shows which extra to install from PyPI, how to use it, and what to expect.

| What you want to do | Guide |
| --- | --- |
| Choose a cache or compare operation semantics | [Pick a cache](cache.md) |
| Cache values or memoize a function in one process | [Memory cache](memory-cache.md) |
| Declare a cache in each module and configure Redis once | [Modular Redis decorators](papilio-redis.md) |
| Share entries across workers, decode typed values, or read keys in bulk | [Redis and Redis Cluster](redis-cache.md) |
| Keep a local tier in front of shared Redis | [Layered cache](layered-cache.md) |
| Inspect latency and loader counts | [Benchmark reports](../benchmarks/README.md) |
