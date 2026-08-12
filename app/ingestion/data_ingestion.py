"""
Data ingestion functions for NEPSE market data.

Implements canonical data contracts and normalization for:
- Instruments (stock metadata)
- OHLCV history
- Latest prices snapshot
- Order book depth
- Fundamentals/parameters
"""

import logging
from datetime import datetime, timezone
from typing import Optional, Dict, Any, List

import pandas as pd

from .http_client import HttpClient, ValidationError, IngestionError

logger = logging.getLogger(__name__)


def normalize_history(
    raw_json: Any,
    symbol: str,
    interval: str = "1d",
) -> pd.DataFrame:
    """
    Convert raw endpoint payload into canonical OHLCV DataFrame.
    
    Args:
        raw_json: Raw JSON response from history endpoint
        symbol: Stock symbol
        interval: Candle interval ('1d', '1w', '1m')
        
    Returns:
        Canonical OHLCV DataFrame with DatetimeIndex in UTC
        
    Raises:
        ValidationError: If data validation fails
    """
    if not raw_json:
        raise ValidationError(f"Empty history data for {symbol}")
    
    # Extract data array from nested structures
    if isinstance(raw_json, dict):
        data_list = raw_json.get("data") or raw_json.get("prices") or raw_json.get("history") or []
    elif isinstance(raw_json, list):
        data_list = raw_json
    else:
        raise ValidationError(f"Unexpected data format for {symbol}: {type(raw_json)}")
    
    if not data_list:
        raise ValidationError(f"No OHLCV records found for {symbol}")
    
    # Parse records
    records = []
    for item in data_list:
        if not isinstance(item, dict):
            continue
        
        # Extract date/timestamp
        date_val = item.get("date") or item.get("timestamp") or item.get("ts") or item.get("published_date")
        if not date_val:
            continue
        
        # Parse timestamp to UTC
        try:
            if isinstance(date_val, (int, float)):
                # Unix timestamp
                ts = datetime.fromtimestamp(date_val, tz=timezone.utc)
            else:
                # String date - try multiple formats
                date_str = str(date_val)[:19]  # Trim to YYYY-MM-DDTHH:MM:SS
                for fmt in ["%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"]:
                    try:
                        ts = datetime.strptime(date_str, fmt).replace(tzinfo=timezone.utc)
                        break
                    except ValueError:
                        continue
                else:
                    logger.warning(f"Could not parse date '{date_val}' for {symbol}")
                    continue
        except Exception as e:
            logger.warning(f"Timestamp parsing error for {symbol}: {e}")
            continue
        
        # Extract OHLCV fields with safe float conversion
        def safe_float(val, default=None) -> Optional[float]:
            if val is None or val == "" or val == "null":
                return default
            try:
                f_val = float(str(val).replace(",", "").strip())
                return f_val if f_val > 0 or default is None else default
            except (ValueError, TypeError):
                return default
        
        open_price = safe_float(item.get("open") or item.get("openPrice"))
        high_price = safe_float(item.get("high") or item.get("highPrice"))
        low_price = safe_float(item.get("low") or item.get("lowPrice"))
        close_price = safe_float(item.get("close") or item.get("closePrice") or item.get("ltp"))
        volume = safe_float(item.get("volume") or item.get("qty") or item.get("totalTradedQuantity"), default=0)
        turnover = safe_float(item.get("turnover") or item.get("totalTurnover"))
        adj_close = safe_float(item.get("adjustedClose") or item.get("adjusted_close"))
        
        # Skip records without valid close price
        if close_price is None or close_price <= 0:
            continue
        
        records.append({
            "timestamp": ts,
            "open": open_price,
            "high": high_price,
            "low": low_price,
            "close": close_price,
            "volume": volume,
            "turnover": turnover,
            "adjusted_close": adj_close,
            "interval": interval,
            "symbol": symbol,
        })
    
    if not records:
        raise ValidationError(f"No valid OHLCV records after parsing for {symbol}")
    
    # Create DataFrame
    df = pd.DataFrame(records)
    
    # Set timestamp as index and sort
    df.set_index("timestamp", inplace=True)
    df.sort_index(inplace=True)
    
    # Ensure monotonic increasing timestamps, drop duplicates
    if not df.index.is_monotonic_increasing:
        logger.warning(f"Timestamps not monotonically increasing for {symbol}, sorting and dropping duplicates")
        df = df[~df.index.duplicated(keep="first")]
        df.sort_index(inplace=True)
    
    # Enforce canonical dtypes
    numeric_cols = ["open", "high", "low", "close", "turnover", "adjusted_close"]
    for col in numeric_cols:
        df[col] = df[col].astype("float64")
    
    if df["volume"].notna().any():
        # Check if all volumes are integers
        if (df["volume"].dropna() == df["volume"].dropna().astype(int)).all():
            df["volume"] = df["volume"].astype("int64")
        else:
            df["volume"] = df["volume"].astype("float64")
    
    df["interval"] = df["interval"].astype(str)
    df["symbol"] = df["symbol"].astype(str)
    
    return df


def validate_depth(raw_json: Any) -> Dict[str, Any]:
    """
    Validate order book depth data against canonical schema.
    
    Args:
        raw_json: Raw JSON response from depth endpoint
        
    Returns:
        Validated depth dict with bids, asks, spread
        
    Raises:
        ValidationError: If validation fails
    """
    if not raw_json:
        raise ValidationError("Empty depth data")
    
    if isinstance(raw_json, dict):
        data = raw_json
    else:
        raise ValidationError(f"Unexpected depth format: {type(raw_json)}")
    
    # Extract required fields
    symbol = data.get("symbol")
    if not symbol:
        raise ValidationError("Missing 'symbol' in depth data")
    
    timestamp = data.get("timestamp") or data.get("ts") or datetime.now(timezone.utc).isoformat()
    
    bids = data.get("bids") or data.get("buy_orders") or []
    asks = data.get("asks") or data.get("sell_orders") or []
    
    if not isinstance(bids, list) or not isinstance(asks, list):
        raise ValidationError("bids and asks must be lists")
    
    # Validate bid/ask structure
    def validate_level(level, side):
        if not isinstance(level, dict):
            raise ValidationError(f"{side} level must be dict")
        if "price" not in level or "size" not in level:
            raise ValidationError(f"{side} level missing price or size")
        return {
            "price": float(level["price"]),
            "size": int(float(level["size"])),
        }
    
    validated_bids = []
    for i, bid in enumerate(bids):
        try:
            validated_bids.append(validate_level(bid, "bid"))
        except Exception as e:
            logger.warning(f"Invalid bid level {i}: {e}")
            continue
    
    validated_asks = []
    for i, ask in enumerate(asks):
        try:
            validated_asks.append(validate_level(ask, "ask"))
        except Exception as e:
            logger.warning(f"Invalid ask level {i}: {e}")
            continue
    
    # Sort bids descending, asks ascending
    validated_bids.sort(key=lambda x: x["price"], reverse=True)
    validated_asks.sort(key=lambda x: x["price"])
    
    # Compute spread
    spread = None
    if validated_bids and validated_asks:
        spread = validated_asks[0]["price"] - validated_bids[0]["price"]
    
    return {
        "symbol": str(symbol),
        "timestamp": timestamp,
        "bids": validated_bids,
        "asks": validated_asks,
        "spread": spread,
    }


def validate_parameters(raw_json: Any) -> Dict[str, Any]:
    """
    Validate fundamentals/parameters data against canonical schema.
    
    Args:
        raw_json: Raw JSON response from parameters endpoint
        
    Returns:
        Validated parameters dict
        
    Raises:
        ValidationError: If validation fails
    """
    if not raw_json:
        raise ValidationError("Empty parameters data")
    
    if isinstance(raw_json, dict):
        data = raw_json
    else:
        raise ValidationError(f"Unexpected parameters format: {type(raw_json)}")
    
    symbol = data.get("symbol")
    if not symbol:
        raise ValidationError("Missing 'symbol' in parameters data")
    
    # Extract parameters dict
    parameters = data.get("parameters") or {}
    if not isinstance(parameters, dict):
        parameters = {}
    
    # Extract corporate actions
    corporate_actions = data.get("corporate_actions") or data.get("dividend_history") or []
    if not isinstance(corporate_actions, list):
        corporate_actions = []
    
    # Normalize corporate actions
    normalized_actions = []
    for action in corporate_actions:
        if not isinstance(action, dict):
            continue
        normalized_actions.append({
            "type": action.get("type") or action.get("action_type") or "dividend",
            "date": action.get("date") or action.get("fiscal_year") or action.get("book_closure_date"),
            "details": action,
        })
    
    return {
        "symbol": str(symbol),
        "parameters": parameters,
        "corporate_actions": normalized_actions,
    }


async def get_instruments(http: HttpClient) -> pd.DataFrame:
    """
    Fetch list of active instruments (stocks) from NEPSE.
    
    Args:
        http: Configured HttpClient instance
        
    Returns:
        DataFrame with columns: symbol, name, sector, exchange, listing_date, metadata_json
        
    Raises:
        IngestionError: On network or API errors
        ValidationError: On malformed response
    """
    response = await http.get("/api/v1/stocks")
    
    # Handle different response structures
    if isinstance(response, list):
        data_list = response
    elif isinstance(response, dict):
        data_list = response.get("data") or response.get("stocks") or response.get("companies") or []
    else:
        raise ValidationError(f"Unexpected instruments response format: {type(response)}")
    
    if not data_list:
        raise ValidationError("No instruments found in response")
    
    records = []
    for item in data_list:
        if not isinstance(item, dict):
            continue
        
        symbol = item.get("symbol") or item.get("stockSymbol") or item.get("ticker")
        if not symbol:
            continue
        
        records.append({
            "symbol": str(symbol).strip().upper(),
            "name": item.get("name") or item.get("companyName") or item.get("securityName") or symbol,
            "sector": item.get("sector") or item.get("sectorName") or "Unknown",
            "exchange": item.get("exchange") or "NEPSE",
            "listing_date": item.get("listingDate") or item.get("listed_date"),
            "metadata_json": item,  # Store full metadata
        })
    
    if not records:
        raise ValidationError("No valid instrument records after parsing")
    
    df = pd.DataFrame(records)
    
    # Ensure canonical dtypes
    df["symbol"] = df["symbol"].astype(str)
    df["name"] = df["name"].astype(str)
    df["sector"] = df["sector"].astype(str)
    df["exchange"] = df["exchange"].astype(str)
    
    return df


async def get_stock_history(
    http: HttpClient,
    symbol: str,
    timeframe: str = "1y",
    interval: str = "1d",
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
) -> pd.DataFrame:
    """
    Fetch historical OHLCV data for a symbol.
    
    Args:
        http: Configured HttpClient instance
        symbol: Stock symbol (e.g., 'NABIL')
        timeframe: Preset range ('1w', '1m', '3m', '6m', '1y', '5y', 'all')
        interval: Candle aggregation ('1d', '1w', '1m')
        start_date: Start date in YYYY-MM-DD format (overrides timeframe)
        end_date: End date in YYYY-MM-DD format
        
    Returns:
        Canonical OHLCV DataFrame indexed by UTC timestamp
        
    Raises:
        IngestionError: On network or API errors
        ValidationError: On malformed response
    """
    params = {"timeframe": timeframe, "interval": interval}
    if start_date:
        params["start_date"] = start_date
    if end_date:
        params["end_date"] = end_date
    
    path = f"/api/v1/stocks/{symbol.upper()}/history"
    response = await http.get(path, params=params)
    
    # Extract data array
    if isinstance(response, list):
        raw_data = response
    elif isinstance(response, dict):
        raw_data = response.get("data") or response.get("history") or response.get("prices") or []
    else:
        raise ValidationError(f"Unexpected history response format: {type(response)}")
    
    return normalize_history(raw_data, symbol, interval)


async def get_latest_prices(http: HttpClient) -> pd.DataFrame:
    """
    Fetch latest price snapshot for all tracked symbols.
    
    Args:
        http: Configured HttpClient instance
        
    Returns:
        DataFrame with columns: symbol, last_price, bid, ask, bid_size, ask_size, timestamp
        
    Raises:
        IngestionError: On network or API errors
        ValidationError: On malformed response
    """
    response = await http.get("/api/v1/market/prices")
    
    # Extract data array
    if isinstance(response, list):
        data_list = response
    elif isinstance(response, dict):
        data_list = response.get("data") or response.get("prices") or response.get("quotes") or []
    else:
        raise ValidationError(f"Unexpected latest prices response format: {type(response)}")
    
    if not data_list:
        raise ValidationError("No price records found in response")
    
    records = []
    for item in data_list:
        if not isinstance(item, dict):
            continue
        
        symbol = item.get("symbol") or item.get("stockSymbol") or item.get("ticker")
        if not symbol:
            continue
        
        # Extract price fields
        def safe_float(val, default=None):
            if val is None or val == "":
                return default
            try:
                return float(str(val).replace(",", "").strip())
            except (ValueError, TypeError):
                return default
        
        records.append({
            "symbol": str(symbol).strip().upper(),
            "last_price": safe_float(item.get("last_price") or item.get("lastTradedPrice") or item.get("ltp") or item.get("close")),
            "bid": safe_float(item.get("bid") or item.get("bidPrice")),
            "ask": safe_float(item.get("ask") or item.get("askPrice")),
            "bid_size": int(safe_float(item.get("bid_size") or item.get("bidQty"), default=0)) if safe_float(item.get("bid_size")) else None,
            "ask_size": int(safe_float(item.get("ask_size") or item.get("askQty"), default=0)) if safe_float(item.get("ask_size")) else None,
            "timestamp": item.get("timestamp") or item.get("ts") or datetime.now(timezone.utc).isoformat(),
        })
    
    if not records:
        raise ValidationError("No valid price records after parsing")
    
    df = pd.DataFrame(records)
    
    # Enforce canonical dtypes
    df["symbol"] = df["symbol"].astype(str)
    df["last_price"] = df["last_price"].astype("float64")
    df["bid"] = df["bid"].astype("float64")
    df["ask"] = df["ask"].astype("float64")
    
    return df


async def get_stock_depth(http: HttpClient, symbol: str) -> Dict[str, Any]:
    """
    Fetch order book depth for a symbol.
    
    Args:
        http: Configured HttpClient instance
        symbol: Stock symbol
        
    Returns:
        Depth dict with bids, asks, spread
        
    Raises:
        IngestionError: On network or API errors
        ValidationError: On malformed response
    """
    path = f"/api/v1/stocks/{symbol.upper()}/depth"
    response = await http.get(path)
    
    return validate_depth(response)


async def get_parameters(http: HttpClient, symbol: str) -> Dict[str, Any]:
    """
    Fetch fundamentals and corporate actions for a symbol.
    
    Args:
        http: Configured HttpClient instance
        symbol: Stock symbol
        
    Returns:
        Parameters dict with fundamentals and corporate_actions
        
    Raises:
        IngestionError: On network or API errors
        ValidationError: On malformed response
    """
    path = f"/api/v1/parameters/values/{symbol.upper()}"
    response = await http.get(path)
    
    return validate_parameters(response)


async def reset_market_prices(http: HttpClient) -> Dict[str, Any]:
    """
    Reset market prices cache and re-fetch from source.
    
    Args:
        http: Configured HttpClient instance
        
    Returns:
        Operation status dict
        
    Raises:
        IngestionError: On network or API errors
    """
    response = await http.post("/api/v1/market/prices/reset")
    return response


async def sync_stock_metadata(http: HttpClient) -> Dict[str, Any]:
    """
    Sync stock metadata from source.
    
    Args:
        http: Configured HttpClient instance
        
    Returns:
        Operation status dict
        
    Raises:
        IngestionError: On network or API errors
    """
    response = await http.post("/api/v1/stocks/sync")
    return response
