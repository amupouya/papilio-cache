# Changelog

## 0.1.0

- Extract memory, Redis and layered caching from Papilio Tools into a standalone package.
- Preserve cache-aside loading, memoization, ordered batches, typed Redis codecs,
  explicit invalidation, and optional Dishka registration.
- Use Papilio Redis binary clients directly for standalone and Cluster caches.
- Declare cache and invalidation decorators in feature modules and configure
  their shared client at startup. Keep backend imports flat at
  `papilio_cache.redis` and `papilio_cache.memory`.
- Publish reproducible Redis benchmarks for single-key and grouped workloads.
