"""
CLI for data ingestion operations.

Provides commands for:
- backfill: Historical data backfill for symbols
- poll-latest: Real-time price polling
- reset: Cache and DB reset operations
"""

import argparse
import asyncio
import logging
import sys
from datetime import datetime, timezone
from typing import Optional

from app.core.config import settings
from app.ingestion.http_client import HttpClient
from app.ingestion.data_ingestion import (
    get_stock_history,
    get_latest_prices,
    reset_market_prices,
    sync_stock_metadata,
)
from app.ingestion.persistence import persist_ohlcv, persist_snapshot
from app.ingestion.cache import invalidate_cache, CacheManager

logging.basicConfig(
    level=logging.INFO,
    format='{"timestamp": "%(asctime)s", "module": "%(name)s", "level": "%(levelname)s", "message": "%(message)s"}',
)
logger = logging.getLogger(__name__)


async def backfill(
    symbol: str,
    start_date: str,
    end_date: Optional[str] = None,
    interval: str = "1d",
    db_url: Optional[str] = None,
) -> dict:
    """
    Backfill historical OHLCV data for a symbol.
    
    Args:
        symbol: Stock symbol (e.g., 'NABIL')
        start_date: Start date in YYYY-MM-DD format
        end_date: End date in YYYY-MM-DD format (default: today)
        interval: Candle interval ('1d', '1w', '1m')
        db_url: Database connection URL
        
    Returns:
        Operation result dict
    """
    logger.info(f"Starting backfill for {symbol} from {start_date} to {end_date or 'today'}")
    
    http = HttpClient(
        base_url=settings.ALL_SCRAPER_BASE_URL,
        timeout=30,
        max_retries=5,
    )
    
    try:
        # Fetch history
        df = await get_stock_history(
            http=http,
            symbol=symbol,
            timeframe="all",
            interval=interval,
            start_date=start_date,
            end_date=end_date,
        )
        
        if df.empty:
            return {
                "success": False,
                "error": "No data returned from history endpoint",
                "rows": 0,
            }
        
        # Persist to database
        rows_persisted = 0
        if db_url:
            rows_persisted = await persist_ohlcv(df, connection_url=db_url)
        else:
            logger.warning("No DB URL provided, skipping persistence")
        
        logger.info(f"Backfill complete: {len(df)} rows fetched, {rows_persisted} persisted")
        
        return {
            "success": True,
            "symbol": symbol,
            "start_date": start_date,
            "end_date": end_date,
            "interval": interval,
            "rows_fetched": len(df),
            "rows_persisted": rows_persisted,
        }
        
    except Exception as e:
        logger.error(f"Backfill failed: {e}", exc_info=True)
        return {
            "success": False,
            "error": str(e),
            "symbol": symbol,
        }
    finally:
        await http.close()


async def poll_latest(
    interval_seconds: int = 5,
    db_url: Optional[str] = None,
    redis_url: Optional[str] = None,
    max_iterations: Optional[int] = None,
) -> dict:
    """
    Poll latest prices at regular intervals.
    
    Args:
        interval_seconds: Polling interval in seconds
        db_url: Database connection URL
        redis_url: Redis connection URL for caching
        max_iterations: Maximum number of iterations (None for infinite)
        
    Returns:
        Operation result dict
    """
    logger.info(f"Starting price polling every {interval_seconds}s")
    
    http = HttpClient(
        base_url=settings.ALL_SCRAPER_BASE_URL,
        timeout=10,
        max_retries=3,
    )
    
    cache = CacheManager(redis_url) if redis_url else None
    
    iteration = 0
    total_snapshots = 0
    
    try:
        while max_iterations is None or iteration < max_iterations:
            iteration += 1
            start_time = datetime.now(timezone.utc)
            
            try:
                # Fetch latest prices
                df = await get_latest_prices(http)
                
                if not df.empty:
                    # Persist to DB
                    if db_url:
                        await persist_snapshot(df, connection_url=db_url)
                    
                    # Cache with short TTL
                    if cache:
                        await cache.set(
                            "latest_prices",
                            df.to_dict(orient="records"),
                            ttl=5,
                        )
                    
                    total_snapshots += len(df)
                    logger.info(
                        f"Iteration {iteration}: Fetched {len(df)} prices",
                        extra={"duration_ms": (datetime.now(timezone.utc) - start_time).total_seconds() * 1000},
                    )
                else:
                    logger.warning(f"Iteration {iteration}: Empty price response")
                
            except Exception as e:
                logger.error(f"Iteration {iteration} failed: {e}")
            
            # Wait for next iteration
            if max_iterations is None or iteration < max_iterations:
                await asyncio.sleep(interval_seconds)
        
        return {
            "success": True,
            "iterations": iteration,
            "total_snapshots": total_snapshots,
        }
        
    except KeyboardInterrupt:
        logger.info("Polling stopped by user")
        return {
            "success": True,
            "iterations": iteration,
            "total_snapshots": total_snapshots,
            "stopped_by_user": True,
        }
    finally:
        await http.close()
        if cache:
            await cache.close()


async def reset(
    db_url: Optional[str] = None,
    redis_url: Optional[str] = None,
    sync_metadata: bool = True,
) -> dict:
    """
    Reset market prices and clear caches.
    
    Args:
        db_url: Database connection URL
        redis_url: Redis connection URL
        sync_metadata: Whether to sync metadata after reset
        
    Returns:
        Operation result dict
    """
    logger.info("Starting reset operation")
    
    http = HttpClient(
        base_url=settings.ALL_SCRAPER_BASE_URL,
        timeout=30,
        max_retries=3,
    )
    
    results = {
        "reset_prices": False,
        "cache_cleared": False,
        "metadata_synced": False,
    }
    
    try:
        # Call reset endpoint
        try:
            reset_result = await reset_market_prices(http)
            results["reset_prices"] = reset_result.get("success", False)
            logger.info(f"Reset prices result: {reset_result}")
        except Exception as e:
            logger.error(f"Reset prices failed: {e}")
            results["reset_prices"] = False
        
        # Clear cache
        if redis_url:
            try:
                cache = CacheManager(redis_url)
                deleted = await cache.invalidate_all()
                results["cache_cleared"] = True
                results["keys_deleted"] = deleted
                logger.info(f"Cleared {deleted} cache keys")
                await cache.close()
            except Exception as e:
                logger.error(f"Cache clear failed: {e}")
                results["cache_cleared"] = False
        else:
            logger.warning("No Redis URL provided, skipping cache clear")
        
        # Sync metadata
        if sync_metadata:
            try:
                sync_result = await sync_stock_metadata(http)
                results["metadata_synced"] = sync_result.get("success", False)
                results["metadata_count"] = sync_result.get("count", 0)
                logger.info(f"Metadata sync result: {sync_result}")
            except Exception as e:
                logger.error(f"Metadata sync failed: {e}")
                results["metadata_synced"] = False
        
        return {
            "success": all([
                results["reset_prices"],
                results["cache_cleared"] or not redis_url,
                results["metadata_synced"] or not sync_metadata,
            ]),
            **results,
        }
        
    except Exception as e:
        logger.error(f"Reset operation failed: {e}", exc_info=True)
        return {
            "success": False,
            "error": str(e),
            **results,
        }
    finally:
        await http.close()


def main():
    """Main CLI entry point."""
    parser = argparse.ArgumentParser(
        description="AlphaLens NEPSE Data Ingestion CLI",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    
    subparsers = parser.add_subparsers(dest="command", help="Available commands")
    
    # Backfill command
    backfill_parser = subparsers.add_parser("backfill", help="Backfill historical data")
    backfill_parser.add_argument("--symbol", required=True, help="Stock symbol (e.g., NABIL)")
    backfill_parser.add_argument("--start", required=True, help="Start date (YYYY-MM-DD)")
    backfill_parser.add_argument("--end", help="End date (YYYY-MM-DD), defaults to today")
    backfill_parser.add_argument("--interval", default="1d", choices=["1d", "1w", "1m"], help="Candle interval")
    backfill_parser.add_argument("--db-url", help="Database connection URL")
    
    # Poll command
    poll_parser = subparsers.add_parser("poll-latest", help="Poll latest prices")
    poll_parser.add_argument("--interval-seconds", type=int, default=5, help="Polling interval")
    poll_parser.add_argument("--db-url", help="Database connection URL")
    poll_parser.add_argument("--redis-url", help="Redis connection URL")
    poll_parser.add_argument("--max-iterations", type=int, help="Max iterations (default: infinite)")
    
    # Reset command
    reset_parser = subparsers.add_parser("reset", help="Reset prices and clear cache")
    reset_parser.add_argument("--db-url", help="Database connection URL")
    reset_parser.add_argument("--redis-url", help="Redis connection URL")
    reset_parser.add_argument("--no-sync", action="store_true", help="Skip metadata sync")
    
    args = parser.parse_args()
    
    if not args.command:
        parser.print_help()
        sys.exit(1)
    
    # Run async command
    if args.command == "backfill":
        result = asyncio.run(backfill(
            symbol=args.symbol,
            start_date=args.start,
            end_date=args.end,
            interval=args.interval,
            db_url=args.db_url,
        ))
    elif args.command == "poll-latest":
        result = asyncio.run(poll_latest(
            interval_seconds=args.interval_seconds,
            db_url=args.db_url,
            redis_url=args.redis_url,
            max_iterations=args.max_iterations,
        ))
    elif args.command == "reset":
        result = asyncio.run(reset(
            db_url=args.db_url,
            redis_url=args.redis_url,
            sync_metadata=not args.no_sync,
        ))
    else:
        parser.print_help()
        sys.exit(1)
    
    # Output result as JSON
    import json
    print(json.dumps(result, indent=2, default=str))
    
    sys.exit(0 if result.get("success") else 1)


if __name__ == "__main__":
    main()
