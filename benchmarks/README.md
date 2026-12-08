<div align="center">
  <h1>Papilio Cache Benchmarks</h1>
  <p>Latency and loader calls on real Redis.</p>
  <p><a href="#single-key-decorators">Single key</a> · <a href="#grouped-lookups">Grouped lookups</a> · <a href="#bulk-redis-commands">Redis commands</a> · <a href="#run-it-yourself">Reproduce</a></p>
</div>

On local Redis, Papilio Cache had **28% lower median latency on a single
cold miss** than py-cachify 3.3.0. For a lookup of 32 keys with 16 misses,
Papilio's grouped decorator used one loader call instead of 16 and had
**84% lower median latency** (1.106 ms vs. 7.016 ms).

[py-cachify 3.3.0](https://pypi.org/project/py-cachify/3.3.0/) is a
comparison for the Redis-backed decorator API. Both libraries used the same
Papilio Redis 0.1.0 client and Redis 8.0.2 instance over a local Unix socket
on Python 3.13.7. The result is an integer. Papilio uses JSON serialization
and py-cachify uses its default pickle serialization.

The [recorded results](results.csv) include p50, p95, and loader counts for
grouped lookups. Each chart uses p50. Lower is better.

## Single-key decorators

![Grouped bar chart comparing p50 latency for single-key calls and concurrent bursts.](charts/single-key.svg)

Each number is the median of three run medians, in milliseconds per call
or per 32-call burst. Cold bursts include a 10 ms simulated loader.

| Workload | Papilio Cache | py-cachify | Lower median latency |
| --- | ---: | ---: | ---: |
| Single hit | 0.100 | 0.110 | 9% |
| Single miss | 0.308 | 0.428 | 28% |
| 32 concurrent hits | 3.195 | 3.862 | 17% |
| 32 concurrent misses for one key | 18.454 | 19.872 | 7% |
| 32 concurrent misses for distinct keys | 18.724 | 20.611 | 9% |

Both libraries executed the loader once per cold same-key burst, and once
per distinct cold key, within the benchmark process. The distinct-key burst
had a slightly higher p95 on Papilio (27.497 ms vs. 26.436 ms) despite its
lower median.

## Grouped lookups

![Grouped latency and loader call counts for 32, 16, and zero cache hits.](charts/grouped.svg)

One Papilio `@cache_many` call was compared with 32 concurrent py-cachify
`@cached` calls. Each scenario ran for 120 measured rounds after warmup.
Hits were seeded before timing. The loaders returned equivalent values
without simulated database latency. Times are medians per lookup in
milliseconds. Loader counts are per lookup.

| Hits out of 32 | Papilio Cache | py-cachify | Lower median latency | Loader calls (Papilio / py-cachify) |
| ---: | ---: | ---: | ---: | ---: |
| 32 | 0.415 | 3.237 | 87% | 0 / 0 |
| 16 | 1.106 | 7.016 | 84% | 1 / 16 |
| 0 | 1.692 | 10.637 | 84% | 1 / 32 |

The grouped comparison measures the benefit of issuing a bulk cache
operation and giving the source one batch of missing keys. It is not a
comparison of two native batch APIs or a measurement of a real database.
Neither benchmark measures multiple processes or remote Redis latency.

## Bulk Redis commands

![Grouped Redis commands compared with 32 concurrent single-key commands.](charts/redis-commands.svg)

The same Papilio Redis cache, byte values, keys, and TTL were used on both
paths. Reads started with 32 warm keys. Conditional writes started with
16 existing keys and verified both the count and the unchanged values.
Values are p50 milliseconds per group of 32 operations.

| Operation | Grouped | Concurrent single-key |
| --- | ---: | ---: |
| `get_many` | 0.353 | 2.672 |
| `set_many` with TTL | 1.109 | 3.384 |
| `add_many` with TTL | 1.111 | 3.552 |
| `delete_many` | 0.171 | 2.509 |

This comparison isolates the grouped path in Papilio Cache. The preceding
sections compare it with py-cachify.

## Run it yourself

From the repository root, use a disposable Redis with no application
traffic. The scripts use unique prefixes, check results, and print p50
and p95. The grouped workload also checks the loader count for each round.

```sh
python -m pip install --group bench '.[redis-json]'
python benchmarks/decorators.py redis://127.0.0.1:6379/0
python benchmarks/batches.py redis://127.0.0.1:6379/0
```

Rebuild the SVGs from the checked-in CSV without running Redis.

```sh
python -m pip install --group plot
python benchmarks/plot.py
```
