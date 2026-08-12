"""
Persistence and caching for AlphaLens feature engineering.

Handles storage of indicators and patterns to database,
and Redis caching for fast retrieval.
"""

import logging
import json
from typing import List, Dict, Any, Optional
from datetime import datetime, timezone

import pandas as pd

logger = logging.getLogger(__name__)

# Try to import database and cache modules from ingestion
try:
    from app.ingestion.persistence import get_db_connection, upsert_dataframe
    from app.ingestion.cache import CacheManager
    
    DB_AVAILABLE = True
    CACHE_AVAILABLE = True
except ImportError as e:
    logger.warning(f"Database/cache modules not available: {e}")
    DB_AVAILABLE = False
    CACHE_AVAILABLE = False


def persist_indicators(df: pd.DataFrame, table: str = "indicators") -> int:
    """
    Persist indicator DataFrame to database.
    
    Args:
        df: DataFrame with indicators (must include 'symbol' column)
        table: Target table name
        
    Returns:
        Number of rows persisted
    """
    if not DB_AVAILABLE:
        logger.warning("Database not available, skipping indicator persistence")
        return 0
    
    if len(df) == 0:
        logger.info("No indicators to persist")
        return 0
    
    try:
        # Ensure timestamp index is a column
        df_to_insert = df.copy()
        if isinstance(df_to_insert.index, pd.DatetimeIndex):
            df_to_insert["timestamp"] = df_to_insert.index
        
        # Upsert to database
        rows = upsert_dataframe(df_to_insert, table_name=table)
        
        logger.info(f"Persisted {rows} indicator rows to {table}")
        return rows
    
    except Exception as e:
        logger.error(f"Error persisting indicators: {e}")
        return 0


def persist_patterns(patterns: List[Dict[str, Any]], symbol: str, table: str = "patterns") -> int:
    """
    Persist pattern detections to database.
    
    Args:
        patterns: List of pattern dicts from detection functions
        symbol: Stock symbol
        table: Target table name
        
    Returns:
        Number of patterns persisted
    """
    if not DB_AVAILABLE:
        logger.warning("Database not available, skipping pattern persistence")
        return 0
    
    if not patterns:
        logger.info("No patterns to persist")
        return 0
    
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        inserted = 0
        for pattern in patterns:
            try:
                # Convert to database record
                record = {
                    "symbol": symbol,
                    "pattern_name": pattern.get("pattern_name", "unknown"),
                    "start_time": pattern.get("start"),
                    "end_time": pattern.get("end"),
                    "confidence": pattern.get("confidence", 0.0),
                    "meta_json": json.dumps(pattern.get("meta", {})),
                    "created_at": datetime.now(timezone.utc),
                }
                
                # Upsert query
                query = f"""
                    INSERT INTO {table} 
                    (symbol, pattern_name, start_time, end_time, confidence, meta_json, created_at)
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (symbol, pattern_name, start_time) 
                    DO UPDATE SET 
                        end_time = EXCLUDED.end_time,
                        confidence = EXCLUDED.confidence,
                        meta_json = EXCLUDED.meta_json
                """
                
                cursor.execute(query, (
                    record["symbol"],
                    record["pattern_name"],
                    record["start_time"],
                    record["end_time"],
                    record["confidence"],
                    record["meta_json"],
                    record["created_at"],
                ))
                
                inserted += 1
            
            except Exception as e:
                logger.warning(f"Error persisting pattern {pattern.get('pattern_name')}: {e}")
                continue
        
        conn.commit()
        cursor.close()
        conn.close()
        
        logger.info(f"Persisted {inserted} patterns to {table}")
        return inserted
    
    except Exception as e:
        logger.error(f"Database error persisting patterns: {e}")
        return 0


def invalidate_feature_cache(symbol: str, key_type: Optional[str] = None) -> bool:
    """
    Invalidate cached features for a symbol.
    
    Args:
        symbol: Stock symbol
        key_type: Type of cache to invalidate ('indicators', 'patterns', or None for all)
        
    Returns:
        True if invalidation successful
    """
    if not CACHE_AVAILABLE:
        logger.warning("Cache not available, skipping invalidation")
        return False
    
    try:
        cache = CacheManager()
        
        if key_type is None or key_type == "indicators":
            # Invalidate all interval caches for this symbol
            for interval in ["1d", "1w", "1m"]:
                cache_key = f"indicators:{symbol}:{interval}"
                cache.delete(cache_key)
        
        if key_type is None or key_type == "patterns":
            cache_key = f"patterns:{symbol}"
            cache.delete(cache_key)
        
        logger.info(f"Invalidated feature cache for {symbol}")
        return True
    
    except Exception as e:
        logger.error(f"Cache invalidation error: {e}")
        return False


def read_indicators(
    symbol: str, 
    start: str, 
    end: str, 
    interval: str = "1d"
) -> Optional[pd.DataFrame]:
    """
    Read indicators from database.
    
    Args:
        symbol: Stock symbol
        start: Start date (YYYY-MM-DD)
        end: End date (YYYY-MM-DD)
        interval: Candle interval
        
    Returns:
        DataFrame with indicators or None if not found
    """
    if not DB_AVAILABLE:
        logger.warning("Database not available")
        return None
    
    try:
        conn = get_db_connection()
        
        query = """
            SELECT timestamp, symbol, sma_20, sma_50, ema_12, ema_26, 
                   rsi_14, macd, macd_signal, atr_14, 
                   bollinger_upper, bollinger_lower, obv
            FROM indicators
            WHERE symbol = %s 
              AND timestamp >= %s 
              AND timestamp <= %s
            ORDER BY timestamp
        """
        
        df = pd.read_sql_query(query, conn, params=(symbol, start, end))
        
        conn.close()
        
        if len(df) > 0:
            df.set_index("timestamp", inplace=True)
        
        return df
    
    except Exception as e:
        logger.error(f"Error reading indicators: {e}")
        return None


def read_patterns(
    symbol: str, 
    start: Optional[str] = None, 
    end: Optional[str] = None,
    limit: int = 100
) -> List[Dict[str, Any]]:
    """
    Read pattern detections from database.
    
    Args:
        symbol: Stock symbol
        start: Start date (optional)
        end: End date (optional)
        limit: Maximum patterns to return
        
    Returns:
        List of pattern dicts
    """
    if not DB_AVAILABLE:
        logger.warning("Database not available")
        return []
    
    try:
        conn = get_db_connection()
        
        conditions = ["symbol = %s"]
        params = [symbol]
        
        if start:
            conditions.append("start_time >= %s")
            params.append(start)
        
        if end:
            conditions.append("end_time <= %s")
            params.append(end)
        
        query = f"""
            SELECT pattern_name, start_time, end_time, confidence, meta_json
            FROM patterns
            WHERE {' AND '.join(conditions)}
            ORDER BY end_time DESC
            LIMIT %s
        """
        
        params.append(limit)
        
        cursor = conn.cursor()
        cursor.execute(query, params)
        rows = cursor.fetchall()
        
        patterns = []
        for row in rows:
            patterns.append({
                "pattern_name": row[0],
                "start": row[1].isoformat() if row[1] else None,
                "end": row[2].isoformat() if row[2] else None,
                "confidence": float(row[3]) if row[3] else 0.0,
                "meta": json.loads(row[4]) if row[4] else {},
            })
        
        cursor.close()
        conn.close()
        
        return patterns
    
    except Exception as e:
        logger.error(f"Error reading patterns: {e}")
        return []
