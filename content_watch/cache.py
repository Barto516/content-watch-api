from django.core.cache.backends.redis import RedisCache
from redis.exceptions import RedisError


class SafeRedisCache(RedisCache):
    """The cache only speeds things up, so the API works without Redis too."""

    def get(self, key, default=None, version=None):
        try:
            return super().get(key, default, version)
        except RedisError:
            return default

    def set(self, *args, **kwargs):
        try:
            super().set(*args, **kwargs)
        except RedisError:
            pass

    def delete(self, *args, **kwargs):
        try:
            return super().delete(*args, **kwargs)
        except RedisError:
            return False
