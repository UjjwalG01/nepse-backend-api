"""
HTTP Client wrapper with configurable base_url, timeout, retries, and exponential backoff.
Supports TLS and reads credentials from environment variables.
"""

import logging
import time
from typing import Optional, Dict, Any
from functools import wraps

import httpx

logger = logging.getLogger(__name__)


class IngestionError(Exception):
    """Base exception for ingestion-related errors."""
    def __init__(self, message: str, status_code: Optional[int] = None, response: Optional[Dict] = None):
        super().__init__(message)
        self.status_code = status_code
        self.response = response or {}


class ValidationError(IngestionError):
    """Raised when data validation fails."""
    pass


class HttpClient:
    """
    HTTP client wrapper with retry logic, exponential backoff, and structured logging.
    
    Attributes:
        base_url: Base URL for API endpoints
        timeout: Request timeout in seconds
        max_retries: Maximum number of retry attempts
        api_key: Optional API key for authentication
    """
    
    def __init__(
        self,
        base_url: str,
        timeout: int = 10,
        max_retries: int = 3,
        api_key: Optional[str] = None,
    ):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.max_retries = max_retries
        self.api_key = api_key
        
        self._client: Optional[httpx.AsyncClient] = None
    
    async def _get_client(self) -> httpx.AsyncClient:
        """Get or create the HTTP client instance."""
        if self._client is None or self._client.is_closed:
            headers = {
                "User-Agent": "AlphaLens-NEPSE-Ingestion/1.0",
                "Accept": "application/json",
            }
            if self.api_key:
                headers["Authorization"] = f"Bearer {self.api_key}"
            
            self._client = httpx.AsyncClient(
                base_url=self.base_url,
                timeout=httpx.Timeout(self.timeout),
                headers=headers,
                follow_redirects=True,
            )
        return self._client
    
    async def close(self):
        """Close the HTTP client session."""
        if self._client and not self._client.is_closed:
            await self._client.aclose()
            self._client = None
    
    async def get(self, path: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """
        Perform a GET request with retry logic and exponential backoff.
        
        Args:
            path: API endpoint path
            params: Optional query parameters
            
        Returns:
            JSON response as dictionary
            
        Raises:
            IngestionError: On network errors or non-2xx responses
        """
        url = f"{self.base_url}/{path.lstrip('/')}"
        
        for attempt in range(self.max_retries):
            try:
                client = await self._get_client()
                start_time = time.time()
                
                response = await client.get(url, params=params)
                duration_ms = (time.time() - start_time) * 1000
                
                logger.info(
                    "HTTP GET completed",
                    extra={
                        "url": url,
                        "status": response.status_code,
                        "duration_ms": round(duration_ms, 2),
                        "attempt": attempt + 1,
                    }
                )
                
                if response.status_code == 200:
                    return response.json()
                elif response.status_code == 404:
                    raise IngestionError(f"Resource not found: {url}", status_code=404)
                elif response.status_code >= 500:
                    # Server error - retry
                    if attempt < self.max_retries - 1:
                        wait_time = self._exponential_backoff(attempt)
                        logger.warning(f"Server error {response.status_code}, retrying in {wait_time}s")
                        await asyncio.sleep(wait_time)
                        continue
                    raise IngestionError(f"Server error after {self.max_retries} retries: {response.status_code}")
                else:
                    raise IngestionError(f"HTTP error {response.status_code}: {response.text}", status_code=response.status_code)
                    
            except httpx.TimeoutException as e:
                if attempt < self.max_retries - 1:
                    wait_time = self._exponential_backoff(attempt)
                    logger.warning(f"Timeout on attempt {attempt + 1}, retrying in {wait_time}s")
                    await asyncio.sleep(wait_time)
                    continue
                raise IngestionError(f"Request timeout after {self.max_retries} attempts") from e
            except httpx.RequestError as e:
                if attempt < self.max_retries - 1:
                    wait_time = self._exponential_backoff(attempt)
                    logger.warning(f"Request error on attempt {attempt + 1}: {e}, retrying in {wait_time}s")
                    await asyncio.sleep(wait_time)
                    continue
                raise IngestionError(f"Request failed after {self.max_retries} attempts: {str(e)}") from e
        
        raise IngestionError(f"Max retries exceeded for {url}")
    
    async def post(self, path: str, json: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """
        Perform a POST request with retry logic and exponential backoff.
        
        Args:
            path: API endpoint path
            json: Optional JSON payload
            
        Returns:
            JSON response as dictionary
            
        Raises:
            IngestionError: On network errors or non-2xx responses
        """
        url = f"{self.base_url}/{path.lstrip('/')}"
        
        for attempt in range(self.max_retries):
            try:
                client = await self._get_client()
                start_time = time.time()
                
                response = await client.post(url, json=json)
                duration_ms = (time.time() - start_time) * 1000
                
                logger.info(
                    "HTTP POST completed",
                    extra={
                        "url": url,
                        "status": response.status_code,
                        "duration_ms": round(duration_ms, 2),
                        "attempt": attempt + 1,
                    }
                )
                
                if response.status_code in (200, 201, 204):
                    try:
                        return response.json() if response.content else {"success": True}
                    except httpx.JSONDecodeError:
                        return {"success": True, "status_code": response.status_code}
                elif response.status_code >= 500:
                    if attempt < self.max_retries - 1:
                        wait_time = self._exponential_backoff(attempt)
                        logger.warning(f"Server error {response.status_code}, retrying in {wait_time}s")
                        await asyncio.sleep(wait_time)
                        continue
                    raise IngestionError(f"Server error after {self.max_retries} retries: {response.status_code}")
                else:
                    raise IngestionError(f"HTTP error {response.status_code}: {response.text}", status_code=response.status_code)
                    
            except httpx.TimeoutException as e:
                if attempt < self.max_retries - 1:
                    wait_time = self._exponential_backoff(attempt)
                    logger.warning(f"Timeout on attempt {attempt + 1}, retrying in {wait_time}s")
                    await asyncio.sleep(wait_time)
                    continue
                raise IngestionError(f"Request timeout after {self.max_retries} attempts") from e
            except httpx.RequestError as e:
                if attempt < self.max_retries - 1:
                    wait_time = self._exponential_backoff(attempt)
                    logger.warning(f"Request error on attempt {attempt + 1}: {e}, retrying in {wait_time}s")
                    await asyncio.sleep(wait_time)
                    continue
                raise IngestionError(f"Request failed after {self.max_retries} attempts: {str(e)}") from e
        
        raise IngestionError(f"Max retries exceeded for {url}")
    
    def _exponential_backoff(self, attempt: int) -> float:
        """Calculate exponential backoff delay with jitter."""
        import random
        base_delay = 1.0
        max_delay = 30.0
        delay = min(base_delay * (2 ** attempt), max_delay)
        jitter = random.uniform(0, 0.1 * delay)
        return delay + jitter


# Import asyncio for use in methods
import asyncio
