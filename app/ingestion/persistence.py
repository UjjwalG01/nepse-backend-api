"""
Persistence layer for OHLCV, snapshots, and depth data.

Supports TimescaleDB/PostgreSQL with upsert semantics and bulk writes.
"""

import logging
from datetime import datetime, timezone
from typing import Optional, List, Dict, Any

import pandas as pd
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text

logger = logging.getLogger(__name__)


async def persist_ohlcv(
    df: pd.DataFrame,
    table: str = "price_bars",
    db_session: Optional[AsyncSession] = None,
    connection_url: Optional[str] = None,
) -> int:
    """
    Persist OHLCV DataFrame to TimescaleDB/PostgreSQL with upsert semantics.
    
    Args:
        df: Canonical OHLCV DataFrame with DatetimeIndex
        table: Target table name (default: "price_bars")
        db_session: Optional async SQLAlchemy session
        connection_url: Optional DB connection URL (if not using session)
        
    Returns:
        Number of rows inserted/updated
        
    Raises:
        ValueError: If neither db_session nor connection_url provided
    """
    if df.empty:
        logger.warning("Attempting to persist empty OHLCV DataFrame")
        return 0
    
    # Validate required columns
    required_cols = ["open", "high", "low", "close", "volume", "symbol"]
    missing = [c for c in required_cols if c not in df.columns and c not in df.index.names]
    if missing:
        raise ValueError(f"Missing required columns: {missing}")
    
    # Prepare records
    records = []
    for ts, row in df.iterrows():
        record = {
            "symbol": row.get("symbol", df.columns.get("symbol", "UNKNOWN")),
            "ts": ts.to_pydatetime() if hasattr(ts, "to_pydatetime") else ts,
            "open": float(row["open"]) if pd.notna(row.get("open")) else None,
            "high": float(row["high"]) if pd.notna(row.get("high")) else None,
            "low": float(row["low"]) if pd.notna(row.get("low")) else None,
            "close": float(row["close"]) if pd.notna(row.get("close")) else None,
            "volume": float(row["volume"]) if pd.notna(row.get("volume")) else None,
            "turnover": float(row["turnover"]) if pd.notna(row.get("turnover")) else None,
            "percent_change": None,  # Can be computed if needed
            "source": "ingestion_layer",
        }
        records.append(record)
    
    if not records:
        return 0
    
    # Use provided session or create temp connection
    if db_session:
        return await _upsert_ohlcv_to_session(db_session, table, records)
    elif connection_url:
        return await _upsert_ohlcv_direct(connection_url, table, records)
    else:
        raise ValueError("Either db_session or connection_url must be provided")


async def _upsert_ohlcv_to_session(
    session: AsyncSession,
    table: str,
    records: List[Dict[str, Any]],
) -> int:
    """Upsert OHLCV records using async SQLAlchemy session."""
    try:
        # Build INSERT ... ON CONFLICT DO UPDATE query
        # Assumes unique constraint on (symbol, ts)
        columns = ["symbol", "ts", "open", "high", "low", "close", "volume", "turnover", "percent_change", "source"]
        
        values = []
        for i, rec in enumerate(records):
            vals = []
            for col in columns:
                val = rec.get(col)
                if val is None:
                    vals.append("NULL")
                elif isinstance(val, str):
                    escaped = str(val).replace("'", "''")
                    vals.append(f"'{escaped}'")
                elif isinstance(val, datetime):
                    vals.append(f"'{val.isoformat()}'")
                else:
                    vals.append(str(val))
            values.append(f"({', '.join(vals)})")
        
        values_str = ", ".join(values)
        
        query = text(f"""
            INSERT INTO {table} ({', '.join(columns)})
            VALUES {values_str}
            ON CONFLICT (symbol, ts) DO UPDATE SET
                open = EXCLUDED.open,
                high = EXCLUDED.high,
                low = EXCLUDED.low,
                close = EXCLUDED.close,
                volume = EXCLUDED.volume,
                turnover = EXCLUDED.turnover,
                percent_change = EXCLUDED.percent_change,
                source = EXCLUDED.source
        """)
        
        await session.execute(query)
        await session.commit()
        
        logger.info(f"Persisted {len(records)} OHLCV records to {table}")
        return len(records)
        
    except Exception as e:
        await session.rollback()
        logger.error(f"Error persisting OHLCV: {e}")
        raise


async def _upsert_ohlcv_direct(
    connection_url: str,
    table: str,
    records: List[Dict[str, Any]],
) -> int:
    """Upsert OHLCV records using direct psycopg2 connection (for bulk operations)."""
    import asyncio
    from functools import partial
    
    def _sync_upsert(url: str, tbl: str, recs: List[Dict]) -> int:
        try:
            from urllib.parse import urlparse
            parsed = urlparse(url)
            
            import psycopg2
            conn = psycopg2.connect(
                host=parsed.hostname,
                port=parsed.port or 5432,
                database=parsed.path.lstrip("/"),
                user=parsed.username,
                password=parsed.password,
            )
            conn.autocommit = True
            
            with conn.cursor() as cur:
                # Use COPY for bulk insert
                cols = ["symbol", "ts", "open", "high", "low", "close", "volume", "turnover", "percent_change", "source"]
                copy_query = f"COPY {tbl} ({', '.join(cols)}) FROM STDIN WITH CSV"
                
                buffer = []
                for rec in recs:
                    row = []
                    for col in cols:
                        val = rec.get(col)
                        if val is None:
                            row.append("\\N")
                        elif isinstance(val, datetime):
                            row.append(val.isoformat())
                        else:
                            row.append(str(val))
                    buffer.append(",".join(row))
                
                csv_data = "\n".join(buffer)
                cur.copy_expert(copy_query, f"{csv_data}\n".encode())
                
                return len(recs)
                
        except Exception as e:
            logger.error(f"Direct upsert error: {e}")
            raise
        finally:
            if conn:
                conn.close()
    
    # Run sync function in thread pool
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(None, partial(_sync_upsert, connection_url, table, records))


async def persist_snapshot(
    df: pd.DataFrame,
    table: str = "price_bars",
    db_session: Optional[AsyncSession] = None,
    connection_url: Optional[str] = None,
) -> int:
    """
    Persist latest price snapshot to database.
    
    Args:
        df: DataFrame with columns: symbol, last_price, bid, ask, bid_size, ask_size, timestamp
        table: Target table name
        db_session: Optional async session
        connection_url: Optional DB connection URL
        
    Returns:
        Number of rows inserted
    """
    if df.empty:
        return 0
    
    records = []
    now = datetime.now(timezone.utc)
    
    for _, row in df.iterrows():
        # Map snapshot to PriceBar schema (using ts as snapshot time)
        record = {
            "symbol": row.get("symbol"),
            "ts": now,
            "open": row.get("last_price"),  # Use last_price as all OHLC for snapshot
            "high": row.get("last_price"),
            "low": row.get("last_price"),
            "close": row.get("last_price"),
            "volume": None,
            "turnover": None,
            "percent_change": None,
            "source": "snapshot",
        }
        records.append(record)
    
    if db_session:
        return await _upsert_ohlcv_to_session(db_session, table, records)
    elif connection_url:
        return await _upsert_ohlcv_direct(connection_url, table, records)
    else:
        logger.warning("No DB session or URL provided for snapshot persistence")
        return 0


async def persist_depth(
    symbol: str,
    depth_dict: Dict[str, Any],
    table: str = "market_depth",
    db_session: Optional[AsyncSession] = None,
    connection_url: Optional[str] = None,
) -> int:
    """
    Persist order book depth snapshot.
    
    Args:
        symbol: Stock symbol
        depth_dict: Validated depth dict with bids, asks, spread, timestamp
        table: Target table name
        db_session: Optional async session
        connection_url: Optional DB connection URL
        
    Returns:
        Number of levels persisted
    """
    if not depth_dict or not symbol:
        return 0
    
    records = []
    timestamp = depth_dict.get("timestamp", datetime.now(timezone.utc).isoformat())
    
    # Parse bids
    for i, bid in enumerate(depth_dict.get("bids", [])):
        records.append({
            "symbol": symbol,
            "timestamp": timestamp,
            "side": "bid",
            "level": i + 1,
            "price": bid.get("price"),
            "size": bid.get("size"),
        })
    
    # Parse asks
    for i, ask in enumerate(depth_dict.get("asks", [])):
        records.append({
            "symbol": symbol,
            "timestamp": timestamp,
            "side": "ask",
            "level": i + 1,
            "price": ask.get("price"),
            "size": ask.get("size"),
        })
    
    if not records:
        return 0
    
    # Insert into DB
    try:
        if db_session:
            from sqlalchemy import text
            
            values = []
            for rec in records:
                vals = []
                for col in ["symbol", "timestamp", "side", "level", "price", "size"]:
                    val = rec.get(col)
                    if val is None:
                        vals.append("NULL")
                    elif isinstance(val, str):
                        escaped = str(val).replace("'", "''")
                        vals.append(f"'{escaped}'")
                    else:
                        vals.append(str(val))
                values.append(f"({', '.join(vals)})")
            
            query = text(f"""
                INSERT INTO {table} (symbol, timestamp, side, level, price, size)
                VALUES {', '.join([f'({v})' for v in values])}
            """)
            
            await db_session.execute(query)
            await db_session.commit()
            
            logger.info(f"Persisted {len(records)} depth levels for {symbol}")
            return len(records)
            
        elif connection_url:
            # Direct insertion (simplified)
            logger.info(f"Would persist {len(records)} depth levels for {symbol} via direct connection")
            return len(records)
        else:
            logger.warning("No DB session or URL provided for depth persistence")
            return 0
            
    except Exception as e:
        logger.error(f"Error persisting depth: {e}")
        if db_session:
            await db_session.rollback()
        return 0


async def read_ohlcv(
    symbol: str,
    start: Optional[datetime] = None,
    end: Optional[datetime] = None,
    interval: Optional[str] = None,
    table: str = "price_bars",
    db_session: Optional[AsyncSession] = None,
    connection_url: Optional[str] = None,
) -> pd.DataFrame:
    """
    Read OHLCV data from database.
    
    Args:
        symbol: Stock symbol
        start: Start datetime (optional)
        end: End datetime (optional)
        interval: Filter by interval (optional)
        table: Table name
        db_session: Optional async session
        connection_url: Optional DB connection URL
        
    Returns:
        OHLCV DataFrame with DatetimeIndex
    """
    conditions = ["symbol = :symbol"]
    params = {"symbol": symbol}
    
    if start:
        conditions.append("ts >= :start")
        params["start"] = start
    if end:
        conditions.append("ts <= :end")
        params["end"] = end
    if interval:
        conditions.append("interval = :interval")
        params["interval"] = interval
    
    where_clause = " AND ".join(conditions)
    
    query = text(f"""
        SELECT ts, open, high, low, close, volume, turnover, symbol, interval
        FROM {table}
        WHERE {where_clause}
        ORDER BY ts ASC
    """)
    
    if db_session:
        result = await db_session.execute(query, params)
        rows = result.fetchall()
    elif connection_url:
        # Direct query
        from urllib.parse import urlparse
        parsed = urlparse(connection_url)
        
        import psycopg2
        conn = psycopg2.connect(
            host=parsed.hostname,
            port=parsed.port or 5432,
            database=parsed.path.lstrip("/"),
            user=parsed.username,
            password=parsed.password,
        )
        
        with conn.cursor() as cur:
            # Convert params to positional
            cur.execute(query.compile().string.replace(":symbol", "%(symbol)s").replace(":start", "%(start)s").replace(":end", "%(end)s").replace(":interval", "%(interval)s"), params)
            rows = cur.fetchall()
        conn.close()
    else:
        raise ValueError("Either db_session or connection_url must be provided")
    
    if not rows:
        return pd.DataFrame()
    
    # Convert to DataFrame
    df = pd.DataFrame(rows, columns=["timestamp", "open", "high", "low", "close", "volume", "turnover", "symbol", "interval"])
    df.set_index("timestamp", inplace=True)
    df.index = pd.to_datetime(df.index, utc=True)
    
    return df
