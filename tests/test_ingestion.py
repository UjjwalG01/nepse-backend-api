"""
Unit tests for data ingestion layer.

Tests cover:
- HTTP client with retries and backoff
- Data normalization and validation
- Cache operations
- Persistence helpers
"""

import pytest
import asyncio
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch
import pandas as pd

from app.ingestion.http_client import HttpClient, IngestionError, ValidationError
from app.ingestion.data_ingestion import (
    normalize_history,
    validate_depth,
    validate_parameters,
)
from app.ingestion.cache import CacheManager, TTL_HISTORY, TTL_LATEST_PRICES, TTL_DEPTH


# ============== HTTP Client Tests ==============

class TestHttpClient:
    """Tests for HttpClient wrapper."""
    
    @pytest.fixture
    def http_client(self):
        return HttpClient(
            base_url="https://api.example.com",
            timeout=5,
            max_retries=2,
        )
    
    @pytest.mark.asyncio
    async def test_exponential_backoff(self, http_client):
        """Test exponential backoff calculation."""
        delay_0 = http_client._exponential_backoff(0)
        delay_1 = http_client._exponential_backoff(1)
        delay_2 = http_client._exponential_backoff(2)
        
        assert 1.0 <= delay_0 <= 1.1
        assert 2.0 <= delay_1 <= 2.2
        assert 4.0 <= delay_2 <= 4.4
    
    @pytest.mark.asyncio
    async def test_get_success(self, http_client):
        """Test successful GET request."""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"data": [{"symbol": "TEST"}]}
        
        with patch.object(http_client, '_get_client') as mock_get_client:
            mock_client = AsyncMock()
            mock_client.get = AsyncMock(return_value=mock_response)
            mock_get_client.return_value = mock_client
            
            result = await http_client.get("/test")
            
            assert result == {"data": [{"symbol": "TEST"}]}
            mock_client.get.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_get_404_raises_error(self, http_client):
        """Test 404 raises IngestionError."""
        mock_response = MagicMock()
        mock_response.status_code = 404
        
        with patch.object(http_client, '_get_client') as mock_get_client:
            mock_client = AsyncMock()
            mock_client.get = AsyncMock(return_value=mock_response)
            mock_get_client.return_value = mock_client
            
            with pytest.raises(IngestionError) as exc_info:
                await http_client.get("/notfound")
            
            assert "Resource not found" in str(exc_info.value)
            assert exc_info.value.status_code == 404
    
    @pytest.mark.asyncio
    async def test_retry_on_timeout(self, http_client):
        """Test retry logic on timeout."""
        import httpx
        
        with patch.object(http_client, '_get_client') as mock_get_client:
            mock_client = AsyncMock()
            mock_client.get = AsyncMock(side_effect=httpx.TimeoutException("Timeout"))
            mock_get_client.return_value = mock_client
            
            with pytest.raises(IngestionError) as exc_info:
                await http_client.get("/timeout")
            
            assert "timeout" in str(exc_info.value).lower()
            # Should have been called max_retries times
            assert mock_client.get.call_count == http_client.max_retries


# ============== Normalization Tests ==============

class TestNormalizeHistory:
    """Tests for OHLCV history normalization."""
    
    def test_normalize_basic_ohlcv(self):
        """Test basic OHLCV normalization."""
        raw_data = [
            {
                "date": "2024-01-15",
                "open": 100.0,
                "high": 105.0,
                "low": 98.0,
                "close": 103.0,
                "volume": 1000,
            }
        ]
        
        df = normalize_history(raw_data, "TEST", "1d")
        
        assert isinstance(df, pd.DataFrame)
        assert len(df) == 1
        assert df.index.name == "timestamp"
        assert df.index[0].tzinfo == timezone.utc
        assert df.loc[df.index[0], "open"] == 100.0
        assert df.loc[df.index[0], "close"] == 103.0
        assert df.loc[df.index[0], "symbol"] == "TEST"
        assert df.loc[df.index[0], "interval"] == "1d"
    
    def test_normalize_handles_nested_response(self):
        """Test normalization with nested JSON structure."""
        raw_data = {
            "data": [
                {"date": "2024-01-15", "open": 100, "high": 105, "low": 98, "close": 103, "volume": 1000}
            ]
        }
        
        df = normalize_history(raw_data, "TEST", "1d")
        assert len(df) == 1
    
    def test_normalize_empty_data_raises_error(self):
        """Test empty data raises ValidationError."""
        with pytest.raises(ValidationError) as exc_info:
            normalize_history([], "TEST", "1d")
        
        assert "Empty history data" in str(exc_info.value)
    
    def test_normalize_drops_duplicates(self):
        """Test duplicate timestamps are dropped."""
        raw_data = [
            {"date": "2024-01-15", "open": 100, "high": 105, "low": 98, "close": 103, "volume": 1000},
            {"date": "2024-01-15", "open": 101, "high": 106, "low": 99, "close": 104, "volume": 1100},
        ]
        
        df = normalize_history(raw_data, "TEST", "1d")
        
        # After deduplication with keep='first', should have only 1 unique timestamp row
        assert len(df.drop_duplicates(keep='first')) == 1
    
    def test_normalize_enforces_dtypes(self):
        """Test canonical dtypes are enforced."""
        raw_data = [
            {"date": "2024-01-15", "open": "100", "high": "105", "low": "98", "close": "103", "volume": "1000"}
        ]
        
        df = normalize_history(raw_data, "TEST", "1d")
        
        assert df["open"].dtype == "float64"
        assert df["close"].dtype == "float64"
        assert df["volume"].dtype in ["int64", "float64"]


# ============== Validation Tests ==============

class TestValidateDepth:
    """Tests for order book depth validation."""
    
    def test_validate_basic_depth(self):
        """Test basic depth validation."""
        raw_data = {
            "symbol": "TEST",
            "bids": [{"price": 100, "size": 50}],
            "asks": [{"price": 102, "size": 30}],
        }
        
        result = validate_depth(raw_data)
        
        assert result["symbol"] == "TEST"
        assert len(result["bids"]) == 1
        assert len(result["asks"]) == 1
        assert result["spread"] == 2.0  # 102 - 100
    
    def test_validate_sorts_bids_asks(self):
        """Test bids sorted desc, asks sorted asc."""
        raw_data = {
            "symbol": "TEST",
            "bids": [{"price": 99, "size": 10}, {"price": 100, "size": 20}],
            "asks": [{"price": 102, "size": 15}, {"price": 101, "size": 25}],
        }
        
        result = validate_depth(raw_data)
        
        assert result["bids"][0]["price"] > result["bids"][1]["price"]
        assert result["asks"][0]["price"] < result["asks"][1]["price"]
    
    def test_validate_empty_raises_error(self):
        """Test empty data raises ValidationError."""
        with pytest.raises(ValidationError) as exc_info:
            validate_depth({})
        
        assert "Missing 'symbol'" in str(exc_info.value)


class TestValidateParameters:
    """Tests for fundamentals/parameters validation."""
    
    def test_validate_basic_parameters(self):
        """Test basic parameters validation."""
        raw_data = {
            "symbol": "TEST",
            "parameters": {"eps": 12.5, "pe_ratio": 15.0},
            "corporate_actions": [
                {"type": "dividend", "date": "2024-07-01", "value": 1.0}
            ],
        }
        
        result = validate_parameters(raw_data)
        
        assert result["symbol"] == "TEST"
        assert result["parameters"]["eps"] == 12.5
        assert len(result["corporate_actions"]) == 1
    
    def test_validate_handles_dividend_history(self):
        """Test dividend_history alias."""
        raw_data = {
            "symbol": "TEST",
            "dividend_history": [{"fiscal_year": "2023", "bonus": 10}],
        }
        
        result = validate_parameters(raw_data)
        
        assert len(result["corporate_actions"]) == 1


# ============== Cache Tests ==============

class TestCacheManager:
    """Tests for Redis cache manager."""
    
    @pytest.fixture
    def cache_manager(self):
        return CacheManager(redis_url="redis://localhost:6379/0", prefix="test")
    
    def test_make_key_history(self, cache_manager):
        """Test history key generation."""
        key = cache_manager._make_key(
            "history",
            symbol="NABIL",
            interval="1d",
            start="2024-01-01",
            end="2024-12-31",
        )
        
        assert key == "test:history:NABIL:1d:2024-01-01:2024-12-31"
    
    def test_make_key_latest_prices(self, cache_manager):
        """Test latest_prices key generation."""
        key = cache_manager._make_key("latest_prices")
        assert key == "test:latest_prices"
    
    def test_make_key_depth(self, cache_manager):
        """Test depth key generation."""
        key = cache_manager._make_key("depth", symbol="NABIL")
        assert key == "test:depth:NABIL"
    
    @pytest.mark.asyncio
    async def test_set_and_get(self, cache_manager):
        """Test cache set and get operations."""
        # Skip if Redis not available
        try:
            await cache_manager._get_client()
        except Exception:
            pytest.skip("Redis not available")
        
        value = {"symbol": "TEST", "price": 100}
        
        result = await cache_manager.set("latest_prices", value, ttl=5)
        assert result is True
        
        cached = await cache_manager.get("latest_prices")
        assert cached == value
    
    @pytest.mark.asyncio
    async def test_delete_pattern(self, cache_manager):
        """Test pattern-based deletion."""
        try:
            await cache_manager._get_client()
        except Exception:
            pytest.skip("Redis not available")
        
        # Set some keys
        await cache_manager.set("history", {"a": 1}, symbol="A")
        await cache_manager.set("history", {"b": 1}, symbol="B")
        
        deleted = await cache_manager.delete_pattern("history:A*")
        assert deleted >= 1
