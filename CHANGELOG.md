# Changelog

## 0.1.2

- Select a single value with `cache.cached(value=...)`.
- Use `cache.cache_many()` with a mapping or convert a result with
  `value=lambda page: {row.id: row for row in page.rows}`. Pass `key` to
  share entries across functions. The result is a dictionary of found IDs
  in first-requested order.
- Invalidate one or many explicit keys from arguments or a successful return
  value with `cache.invalidate` and `cache.invalidate_many`.
- Use native bulk deletion on bound memory, Redis and layered backends.

## 0.1.1

- Bind one backend per application execution and use async module decorators with
  automatic typed keys or explicit keys shared by single reads, batches and invalidation.
- Cache importable Python objects in trusted Redis without registering each class.
- Run cache fills in the owner's task so request-scoped dependencies keep their lifetime.
- Share layered invalidation across Redis subscribers and bypass local reads on disconnect.

## 0.1.0

- Extract memory, Redis and layered caching from Papilio Tools into a standalone package.
- Preserve cache-aside loading, memoization, ordered batches, typed Redis codecs,
  explicit invalidation, and optional Dishka registration.
- Use Papilio Redis binary clients directly for standalone and Cluster caches.
- Declare cache and invalidation decorators in feature modules and configure
  their shared client at startup. Keep backend imports flat at
  `papilio_cache.redis` and `papilio_cache.memory`.
- Publish reproducible Redis benchmarks for single-key and grouped workloads.
