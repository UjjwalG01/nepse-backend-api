from datetime import datetime, timedelta, date
from typing import Dict, Any, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy import delete

from app.core.database import get_db
from app.services.market_service import MarketDataService
from app.clients.all_scraper import AllScraperClient
from app.models.schema import IngestionRun, Instrument, PriceBar

router = APIRouter()
all_scraper = AllScraperClient()


# ------------------------------------------------------------------
# STOCK METADATA & HISTORICAL ENDPOINTS
# ------------------------------------------------------------------

@router.get("/stocks")
async def get_instruments(db: AsyncSession = Depends(get_db)):
    """Fetches active instrument list for dashboard (auto-syncs on cold start)."""
    stmt = select(Instrument).where(Instrument.is_active == True)
    result = await db.execute(stmt)
    instruments = result.scalars().all()
    
    if not instruments:
        service = MarketDataService(db)
        await service.sync_instruments()
        result = await db.execute(stmt)
        instruments = result.scalars().all()

    return {"success": True, "count": len(instruments), "data": instruments}

@router.post("/market/prices/reset")
async def reset_market_prices(db: AsyncSession = Depends(get_db)) -> Dict[str, Any]:
    """Purges all existing price bar history and re-fetches clean data from scrapers."""
    service = MarketDataService(db)
    result = await service.reset_and_resync_prices()
    
    if not result.get("success"):
        raise HTTPException(
            status_code=500, 
            detail=f"Failed to reset market data: {result.get('error', 'Unknown error')}"
        )
    
    return result


@router.post("/stocks/sync")
async def sync_stock_metadata(db: AsyncSession = Depends(get_db)):
    """Triggers stock metadata sync into DB SSOT."""
    service = MarketDataService(db)
    return await service.sync_instruments()


def process_historical_bars(
    raw_bars: List[Dict[str, Any]],
    timeframe: Optional[str] = "1y",
    interval: Optional[str] = "1d",
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Filters history by timeframe/date bounds and resamples daily bars into 1w/1m candles."""
    if not raw_bars:
        return []

    # 1. Parse date boundaries
    today = date.today()
    min_date = None
    max_date = today

    if start_date:
        try:
            min_date = datetime.strptime(start_date, "%Y-%m-%d").date()
        except ValueError:
            pass
    elif timeframe and timeframe.lower() != "all":
        tf_map = {
            "1w": timedelta(days=7),
            "1m": timedelta(days=30),
            "3m": timedelta(days=90),
            "6m": timedelta(days=180),
            "1y": timedelta(days=365),
            "5y": timedelta(days=1825),
        }
        delta = tf_map.get(timeframe.lower(), timedelta(days=365))
        min_date = today - delta

    if end_date:
        try:
            max_date = datetime.strptime(end_date, "%Y-%m-%d").date()
        except ValueError:
            pass

    # 2. Filter records within min_date and max_date
    filtered_bars = []
    for bar in raw_bars:
        d_str = bar.get("date")
        if not d_str:
            continue
        try:
            bar_date = datetime.strptime(str(d_str)[:10], "%Y-%m-%d").date()
            if min_date and bar_date < min_date:
                continue
            if max_date and bar_date > max_date:
                continue
            filtered_bars.append({**bar, "_parsed_date": bar_date})
        except ValueError:
            continue

    filtered_bars.sort(key=lambda x: x["_parsed_date"])

    # 3. Handle Granularity Resampling
    target_interval = (interval or "1d").lower()
    if target_interval in ["1d", "daily"] or not filtered_bars:
        return [{k: v for k, v in b.items() if k != "_parsed_date"} for b in reversed(filtered_bars)]

    grouped: Dict[str, List[Dict[str, Any]]] = {}
    for bar in filtered_bars:
        p_date = bar["_parsed_date"]
        if target_interval in ["1w", "weekly"]:
            iso_year, iso_week, _ = p_date.isocalendar()
            key = f"{iso_year}-W{iso_week:02d}"
        elif target_interval in ["1m", "monthly"]:
            key = p_date.strftime("%Y-%m")
        else:
            key = str(p_date)

        grouped.setdefault(key, []).append(bar)

    resampled_bars = []
    for key, period_bars in grouped.items():
        open_price = period_bars[0].get("open", 0.0)
        close_price = period_bars[-1].get("close", 0.0)
        high_price = max(b.get("high", 0.0) for b in period_bars)
        low_price = min(b.get("low", 0.0) for b in period_bars)
        total_vol = sum(b.get("volume", 0.0) for b in period_bars)
        total_turnover = sum(b.get("turnover", 0.0) for b in period_bars)
        period_date = period_bars[-1]["date"]

        resampled_bars.append({
            "date": period_date,
            "period_key": key,
            "open": open_price,
            "high": high_price,
            "low": low_price,
            "close": close_price,
            "volume": total_vol,
            "turnover": total_turnover,
        })

    return list(reversed(resampled_bars))


@router.get("/stocks/{symbol}/history")
async def get_stock_history(
    symbol: str,
    timeframe: Optional[str] = Query(
        default="1y",
        description="Preset range: '1w', '1m', '3m', '6m', '1y', '5y', 'all'"
    ),
    interval: Optional[str] = Query(
        default="1d",
        description="Candle aggregation: '1d' (daily), '1w' (weekly), '1m' (monthly)"
    ),
    start_date: Optional[str] = Query(default=None, description="Format: YYYY-MM-DD"),
    end_date: Optional[str] = Query(default=None, description="Format: YYYY-MM-DD"),
    db: AsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """Fetches historical price bars with dynamic date range filtering and candle resampling."""
    clean_symbol = symbol.strip().upper()

    # 1. Query DB for up to 5 years of local records
    stmt = (
        select(PriceBar)
        .where(PriceBar.symbol == clean_symbol)
        .order_by(PriceBar.ts.desc())
        .limit(1825)
    )
    result = await db.execute(stmt)
    db_bars = result.scalars().all()

    raw_data = []
    source = "database"

    if db_bars and len(db_bars) > 10:
        raw_data = [
            {
                "date": bar.ts.strftime("%Y-%m-%d") if bar.ts else None,
                "open": bar.open,
                "high": bar.high,
                "low": bar.low,
                "close": bar.close,
                "volume": bar.volume,
                "turnover": 0.0,
            }
            for bar in db_bars
        ]
    else:
        # Fall back to remote scraper CDN for full history
        raw_data = await all_scraper.get_price_history(clean_symbol)
        source = "nepse_all_scraper_cdn"

    # 2. Apply filtering and candle aggregation
    processed_history = process_historical_bars(
        raw_bars=raw_data,
        timeframe=timeframe,
        interval=interval,
        start_date=start_date,
        end_date=end_date,
    )

    return {
        "success": True,
        "symbol": clean_symbol,
        "timeframe": timeframe,
        "interval": interval,
        "source": source,
        "count": len(processed_history),
        "data": processed_history,
    }


@router.get("/stocks/{symbol}/depth")
async def get_stock_depth(symbol: str) -> Dict[str, Any]:
    """Fetches market order book depth from live scraper with off-hours fallback."""
    clean_symbol = symbol.strip().upper()

    # Attempt live market depth if LiveNepseClient is configured
    try:
        from app.clients.live_nepse import LiveNepseClient
        live_client = LiveNepseClient()
        depth_data = await live_client.get_market_depth(clean_symbol)
        
        if depth_data and (depth_data.get("buy_orders") or depth_data.get("sell_orders")):
            return {
                "success": True,
                "symbol": clean_symbol,
                "buy_orders": depth_data.get("buy_orders", []),
                "sell_orders": depth_data.get("sell_orders", []),
                "message": "Live market depth retrieved"
            }
    except Exception as e:
        # Fall back cleanly on connection errors, auth failures, or missing live client
        pass

    # Standard off-hours / fallback payload expected by frontend UI widgets
    return {
        "success": True,
        "symbol": clean_symbol,
        "buy_orders": [],
        "sell_orders": [],
        "message": "Market depth is available during live trading hours (Sun–Thu 11:00 AM–3:00 PM NPT)"
    }

# ------------------------------------------------------------------
# MARKET PRICES & PARAMETER REGISTRY
# ------------------------------------------------------------------

@router.get("/market/prices")
async def get_latest_prices(response: Response, db: AsyncSession = Depends(get_db)):
    """Fetches live quotes with direct scraper fallback."""
    service = MarketDataService(db)
    try:
        data = await service.get_latest_prices()
        response.headers["X-Data-Source"] = data.get("source", "unknown")
        return {"success": True, **data}
    except Exception as e:
        raw_data = await all_scraper.get_latest_prices()
        if raw_data:
            response.headers["X-Data-Source"] = "all_scraper_fallback"
            return {"success": True, "source": "all_scraper_fallback", "data": raw_data}
        raise HTTPException(status_code=503, detail=f"Market data service unavailable: {str(e)}")


@router.get("/parameters/values/{symbol}")
async def get_parameter_values(symbol: str) -> Dict[str, Any]:
    """Fetches fundamental parameters and corporate action history."""
    dividends = await all_scraper.get_dividends(symbol)
    rights = await all_scraper.get_right_shares(symbol)
    
    return {
        "success": True,
        "symbol": symbol.upper(),
        "parameters": {
            "dividend_history": dividends,
            "right_share_history": rights,
            "data_source": "nepse_all_scraper"
        }
    }


# ------------------------------------------------------------------
# INGESTION & SYSTEM HEALTH
# ------------------------------------------------------------------

@router.get("/ingestion/status")
async def get_ingestion_status() -> Dict[str, Any]:
    """Health status indicator for external scraper sources."""
    status_data = await all_scraper.get_status()
    if not status_data or status_data.get("status") == "DEGRADED":
        return {
            "status": "DEGRADED",
            "all_scraper_online": False,
            "last_scrape": None,
            "message": "Scraper status endpoint unreachable"
        }

    return {
        "status": status_data.get("status", "ONLINE"),
        "all_scraper_online": status_data.get("all_scraper_online", True),
        "last_scrape": status_data.get("last_updated") or status_data.get("timestamp") or status_data.get("last_scrape"),
        "details": status_data,
    }


@router.get("/ingestion/runs")
async def get_ingestion_runs(
    limit: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Retrieves ingestion background execution logs."""
    stmt = select(IngestionRun).order_by(IngestionRun.started_at.desc()).limit(limit)
    result = await db.execute(stmt)
    runs = result.scalars().all()

    formatted_runs = [
        {
            "id": run.id,
            "source_name": run.source_name,
            "status": run.status,
            "started_at": run.started_at.isoformat() if run.started_at else None,
            "finished_at": run.finished_at.isoformat() if run.finished_at else None,
            "records_processed": run.records_processed,
            "error_message": run.error_message,
        }
        for run in runs
    ]
    return {"success": True, "count": len(formatted_runs), "data": formatted_runs}


@router.get("/health")
async def health_check(db: AsyncSession = Depends(get_db)):
    """Backend system health check."""
    stmt = (
        select(IngestionRun)
        .where(IngestionRun.status == "SUCCESS")
        .order_by(IngestionRun.finished_at.desc())
        .limit(1)
    )
    result = await db.execute(stmt)
    last_run = result.scalars().first()

    return {
        "status": "healthy",
        "database": "connected",
        "last_successful_sync": (
            last_run.finished_at.isoformat() if last_run and last_run.finished_at else None
        ),
        "last_sync_source": last_run.source_name if last_run else None,
    }