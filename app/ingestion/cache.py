"""
Redis caching layer for ingestion data.

Provides TTL-based caching with invalidation hooks for:
- History data (TTL: 1 hour)
- Latest prices (TTL: 5 seconds)
- Depth data (TTL: 2 seconds)
"""

import json
import logging
from datetime import datetime, timezone
from typing import Optional, Any, Dict

import redis.asyncio as redis

logger = logging.getLogger(__name__)

# Default TTLs in seconds
TTL_HISTORY = 3600  # 1 hour
TTL_LATEST_PRICES = 5  # 5 seconds
TTL_DEPTH = 2  # 2 seconds


class CacheManager:
    """
    Async Redis cache manager with typed get/set and key generation.
    
    Attributes:
        redis_url: Redis connection URL
        prefix: Key prefix for namespacing
    """
    
    def __init__(self, redis_url: str = "redis://localhost:6379/0", prefix: str = "alp"):
        self.redis_url = redis_url
        self.prefix = prefix
        self._client: Optional[redis.Redis] = None
    
    async def _get_client(self) -> redis.Redis:
        """Get or create Redis client."""
        if self._client is None:
            self._client = redis.from_url(
                self.redis_url,
                encoding="utf-8",
                decode_responses=True,
            )
        return self._client
    
    async def close(self):
        """Close Redis connection."""
        if self._client:
            await self._client.close()
            self._client = None
    
    def _make_key(self, key_type: str, **kwargs) -> str:
        """Generate cache key with prefix."""
        parts = [self.prefix, key_type]
        
        if key_type == "history":
            symbol = kwargs.get("symbol", "")
            interval = kwargs.get("interval", "")
            start = kwargs.get("start", "")
            end = kwargs.get("end", "")
            parts.extend([symbol, interval, start, end])
        elif key_type == "latest_prices":
            pass  # Single key
        elif key_type == "depth":
            symbol = kwargs.get("symbol", "")
            parts.append(symbol)
        elif key_type == "instruments":
            pass  # Single key
        elif key_type == "parameters":
            symbol = kwargs.get("symbol", "")
            parts.append(symbol)
        
        return ":".join(str(p) for p in parts if p)
    
    async def get(self, key_type: str, **kwargs) -> Optional[Any]:
        """
        Get cached value by key type and parameters.
        
        Args:
            key_type: One of 'history', 'latest_prices', 'depth', 'instruments', 'parameters'
            **kwargs: Key parameters (symbol, interval, start, end)
            
        Returns:
            Cached value or None if not found/expired
        """
        try:
            client = await self._get_client()
            key = self._make_key(key_type, **kwargs)
            
            value = await client.get(key)
            if value:
                logger.debug(f"Cache hit for {key}")
                return json.loads(value)
            else:
                logger.debug(f"Cache miss for {key}")
                return None
        except Exception as e:
            logger.warning(f"Cache get error for {key_type}: {e}")
            return None
    
    async def set(
        self,
        key_type: str,
        value: Any,
        ttl: Optional[int] = None,
        **kwargs,
    ) -> bool:
        """
        Set cached value with TTL.
        
        Args:
            key_type: One of 'history', 'latest_prices', 'depth', 'instruments', 'parameters'
            value: Value to cache (must be JSON-serializable)
            ttl: Time-to-live in seconds (uses default if not provided)
            **kwargs: Key parameters
            
        Returns:
            True if successful, False otherwise
        """
        try:
            client = await self._get_client()
            key = self._make_key(key_type, **kwargs)
            
            # Use provided TTL or default based on key type
            if ttl is None:
                ttl_map = {
                    "history": TTL_HISTORY,
                    "latest_prices": TTL_LATEST_PRICES,
                    "depth": TTL_DEPTH,
                    "instruments": TTL_HISTORY,
                    "parameters": TTL_HISTORY,
                }
                ttl = ttl_map.get(key_type, TTL_HISTORY)
            
            serialized = json.dumps(value, default=str)
            await client.setex(key, ttl, serialized)
            logger.debug(f"Cached {key} with TTL={ttl}s")
            return True
        except Exception as e:
            logger.warning(f"Cache set error for {key_type}: {e}")
            return False
    
    async def delete(self, key_type: str, **kwargs) -> bool:
        """
        Delete cached value by key type and parameters.
        
        Args:
            key_type: One of 'history', 'latest_prices', 'depth', 'instruments', 'parameters'
            **kwargs: Key parameters
            
        Returns:
            True if key was deleted, False otherwise
        """
        try:
            client = await self._get_client()
            key = self._make_key(key_type, **kwargs)
            
            result = await client.delete(key)
            if result:
                logger.info(f"Deleted cache key {key}")
            return bool(result)
        except Exception as e:
            logger.warning(f"Cache delete error for {key_type}: {e}")
            return False
    
    async def delete_pattern(self, pattern: str) -> int:
        """
        Delete all keys matching a pattern.
        
        Args:
            pattern: Glob-style pattern (e.g., "alp:history:NABIL:*")
            
        Returns:
            Number of keys deleted
        """
        try:
            client = await self._get_client()
            keys = []
            async for key in client.scan_iter(match=f"{self.prefix}:{pattern}"):
                keys.append(key)
            
            if keys:
                deleted = await client.delete(*keys)
                logger.info(f"Deleted {deleted} keys matching pattern '{pattern}'")
                return deleted
            return 0
        except Exception as e:
            logger.warning(f"Cache delete_pattern error for '{pattern}': {e}")
            return 0
    
    async def invalidate_symbol(self, symbol: str) -> int:
        """
        Invalidate all cache entries for a symbol.
        
        Args:
            symbol: Stock symbol
            
        Returns:
            Number of keys deleted
        """
        count = 0
        patterns = [
            f"history:{symbol}:*",
            f"depth:{symbol}",
            f"parameters:{symbol}",
        ]
        
        for pattern in patterns:
            count += await self.delete_pattern(pattern)
        
        return count
    
    async def invalidate_all(self) -> int:
        """
        Invalidate all cache entries with this prefix.
        
        Returns:
            Number of keys deleted
        """
        return await self.delete_pattern("*")


async def invalidate_cache(
    symbol: Optional[str] = None,
    key_type: Optional[str] = None,
    redis_url: str = "redis://localhost:6379/0",
) -> int:
    """
    Convenience function to invalidate cache entries.
    
    Args:
        symbol: Symbol to invalidate (optional, invalidates all if None)
        key_type: Specific key type to invalidate (optional)
        redis_url: Redis connection URL
        
    Returns:
        Number of keys deleted
    """
    cache = CacheManager(redis_url)
    
    try:
        if symbol:
            if key_type:
                return await cache.delete(key_type, symbol=symbol)
            else:
                return await cache.invalidate_symbol(symbol)
        elif key_type:
            return await cache.delete_pattern(f"{key_type}:*")
        else:
            return await cache.invalidate_all()
    finally:
        await cache.close()


# Metrics tracking (for Prometheus export)
cache_metrics = {
    "hits": 0,
    "misses": 0,
    "errors": 0,
}


def record_hit():
    cache_metrics["hits"] += 1


def record_miss():
    cache_metrics["misses"] += 1


def record_error():
    cache_metrics["errors"] += 1


def get_metrics() -> Dict[str, int]:
    """Get current cache metrics."""
    return cache_metrics.copy()
