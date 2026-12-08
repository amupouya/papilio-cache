from datetime import timedelta

from redis.asyncio import RedisCluster

from ._redis import RedisCache


class ClusterCache(RedisCache):
    def __init__(
        self, client: RedisCluster, *, namespace: str, ttl: timedelta | None
    ) -> None:
        if client.encoder.decode_responses:
            raise ValueError("RedisCache requires decode_responses=False.")
        self._setup(
            client,
            namespace,
            ttl,
            client.mget_nonatomic,
            client.mset_nonatomic,
            transaction=False,
        )
