"""
Phase 4 & 5: API Routes for Market Data
Endpoints: stocks, history, prices, depth, parameters
"""
from fastapi import APIRouter, HTTPException, Query
from typing import List, Optional
import pandas as pd
from datetime import datetime

# Mock data generators (Replace with actual Phase 1 calls)
def get_instruments_mock():
    return [
        {"symbol": "NABIL", "name": "Nabil Bank Ltd", "sector": "Banking", "exchange": "NEPSE"},
        {"symbol": "NICA", "name": "Nepal Investment Bank", "sector": "Banking", "exchange": "NEPSE"},
        {"symbol": "UNI", "name": "Unilever Nepal", "sector": "Manufacturing", "exchange": "NEPSE"}
    ]

def get_history_mock(symbol: str, **kwargs):
    # Generate mock OHLCV
    dates = pd.date_range(start="2023-01-01", periods=100, freq='D')
    return [
        {
            "timestamp": d.isoformat(),
            "open": 500.0 + i % 10,
            "high": 510.0 + i % 10,
            "low": 495.0 + i % 10,
            "close": 505.0 + i % 10,
            "volume": 10000 + i * 100,
            "interval": "1d",
            "symbol": symbol
        }
        for i, d in enumerate(dates)
    ]

router = APIRouter()

@router.get("/stocks", response_model=List[dict], tags=["Market Data"])
async def api_get_instruments(
    sector: Optional[str] = Query(None),
    active: bool = Query(True),
    limit: int = Query(100, le=1000),
    offset: int = Query(0, ge=0)
):
    """Get list of stock instruments with optional filtering"""
    data = get_instruments_mock()
    if sector:
        data = [s for s in data if s['sector'] == sector]
    return data[offset:offset+limit]

@router.get("/stocks/{symbol}/history", response_model=List[dict], tags=["Market Data"])
async def api_get_stock_history(
    symbol: str,
    timeframe: str = Query("1y", pattern="^[0-9]+[dwm]$"),
    interval: str = Query("1d", pattern="^[0-9]+[mhd]$"),
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    limit: int = Query(10000, le=100000),
    offset: int = Query(0, ge=0)
):
    """Get historical OHLCV data for a symbol"""
    # In production: Call Phase 1 ingestion.get_stock_history()
    data = get_history_mock(symbol)
    return data[offset:offset+limit]

@router.get("/market/prices", response_model=List[dict], tags=["Market Data"])
async def api_get_latest_prices():
    """Get latest price snapshots for all tracked symbols"""
    # In production: Call Phase 1 cache or DB
    return [
        {"symbol": "NABIL", "last_price": 545.0, "bid": 544.0, "ask": 546.0, "timestamp": datetime.utcnow().isoformat()},
        {"symbol": "NICA", "last_price": 890.0, "bid": 888.0, "ask": 892.0, "timestamp": datetime.utcnow().isoformat()}
    ]

@router.get("/stocks/{symbol}/depth", response_model=dict, tags=["Market Data"])
async def api_get_stock_depth(symbol: str):
    """Get order book depth for a symbol"""
    # In production: Call Phase 1 ingestion.get_stock_depth()
    return {
        "symbol": symbol,
        "timestamp": datetime.utcnow().isoformat(),
        "bids": [{"price": 544.0, "size": 100}, {"price": 543.0, "size": 200}],
        "asks": [{"price": 546.0, "size": 150}, {"price": 547.0, "size": 250}],
        "spread": 2.0
    }

@router.get("/parameters/values/{symbol}", response_model=dict, tags=["Market Data"])
async def api_get_parameters(symbol: str):
    """Get fundamentals and corporate actions for a symbol"""
    # In production: Call Phase 1 ingestion.get_parameters()
    return {
        "symbol": symbol,
        "parameters": {"eps": 12.5, "pe_ratio": 15.2, "book_value": 320.0},
        "corporate_actions": [{"type": "dividend", "date": "2024-07-01", "value": 1.0}]
    }
