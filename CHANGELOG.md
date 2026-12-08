# Changelog

## 0.1.0.dev0

- Extract memory, Redis and layered caching from Papilio Tools into a standalone package.
- Preserve cache-aside loading, memoization, ordered batches, typed Redis codecs,
  explicit invalidation, and optional Dishka registration.
- Document composition with an application-owned Papilio Redis client.
