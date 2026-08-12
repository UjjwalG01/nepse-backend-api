"""
Phase 4: Authentication and Rate Limiting
API Key based auth with scopes
"""
from fastapi import Security, HTTPException, status, Request
from fastapi.security import APIKeyHeader
from typing import Dict, Optional, Set
import time
from collections import defaultdict

API_KEY_HEADER = APIKeyHeader(name="X-API-Key", auto_error=False)

# In production: Load from environment or secrets manager
API_KEYS = {
    "demo-key-123": {"scopes": {"read:public", "read:private"}, "name": "Demo User"},
    "admin-key-456": {"scopes": {"read:public", "read:private", "write:admin"}, "name": "Admin User"}
}

# Rate limiting storage (In production: Use Redis)
rate_limit_store: Dict[str, list] = defaultdict(list)

class RateLimiter:
    def __init__(self, requests_per_minute: int = 60, burst: int = 120):
        self.rpm = requests_per_minute
        self.burst = burst
    
    def is_allowed(self, api_key: str) -> bool:
        now = time.time()
        window_start = now - 60  # 1 minute window
        
        # Clean old entries
        rate_limit_store[api_key] = [t for t in rate_limit_store[api_key] if t > window_start]
        
        # Check limit
        if len(rate_limit_store[api_key]) >= self.burst:
            return False
        
        rate_limit_store[api_key].append(now)
        return True

rate_limiter = RateLimiter()

async def get_api_key(api_key_header: str = Security(API_KEY_HEADER)) -> Optional[dict]:
    """Validate API key and return user info"""
    if not api_key_header:
        return None
    
    if api_key_header not in API_KEYS:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid API key"
        )
    
    # Check rate limit
    if not rate_limiter.is_allowed(api_key_header):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded. Try again later."
        )
    
    return API_KEYS[api_key_header]

async def require_scope(required_scope: str):
    """Dependency to check if user has required scope"""
    async def scope_checker(user: dict = Security(get_api_key)):
        if user is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication required"
            )
        
        if required_scope not in user.get("scopes", set()):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Missing required scope: {required_scope}"
            )
        
        return user
    
    return scope_checker

# Convenience dependencies
require_read_public = require_scope("read:public")
require_read_private = require_scope("read:private")
require_write_admin = require_scope("write:admin")

def add_rate_limit_headers(response):
    """Add X-RateLimit-* headers to response"""
    # In production: Calculate remaining from Redis
    response.headers["X-RateLimit-Limit"] = "120"
    response.headers["X-RateLimit-Remaining"] = "119"
    response.headers["X-RateLimit-Reset"] = str(int(time.time()) + 60)
    return response
