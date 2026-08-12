"""
AlphaLens NEPSE Data Engine - Phase 1: Data Ingestion Layer

This module implements production-grade data ingestion for NEPSE market data.
It provides HTTP client wrappers, data normalization, persistence, and caching.
"""

from .http_client import HttpClient, ValidationError, IngestionError
from .data_ingestion import (
    get_instruments,
    get_stock_history,
    get_latest_prices,
    get_stock_depth,
    get_parameters,
    reset_market_prices,
    sync_stock_metadata,
    normalize_history,
    validate_depth,
    validate_parameters,
)
from .persistence import persist_ohlcv, persist_snapshot, persist_depth, read_ohlcv
from .cache import CacheManager, invalidate_cache

__all__ = [
    # Client
    "HttpClient",
    # Exceptions
    "ValidationError",
    "IngestionError",
    # Ingestion functions
    "get_instruments",
    "get_stock_history",
    "get_latest_prices",
    "get_stock_depth",
    "get_parameters",
    "reset_market_prices",
    "sync_stock_metadata",
    # Normalization & Validation
    "normalize_history",
    "validate_depth",
    "validate_parameters",
    # Persistence
    "persist_ohlcv",
    "persist_snapshot",
    "persist_depth",
    "read_ohlcv",
    # Caching
    "CacheManager",
    "invalidate_cache",
]
