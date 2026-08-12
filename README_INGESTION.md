# AlphaLens NEPSE Data Engine - Phase 1: Data Ingestion

## Overview

This module implements a production-grade data ingestion layer for NEPSE (Nepal Stock Exchange) market data. It provides robust HTTP client wrappers, data normalization, persistence to TimescaleDB/PostgreSQL, and Redis caching.

## Architecture

```
┌─────────────────┐     ┌──────────────────┐     ┌─────────────────┐
│  NEPSE APIs     │────▶│  HttpClient      │────▶│  Data Ingestion │
│  /api/v1/*      │     │  (retry/backoff) │     │  Functions      │
└─────────────────┘     └──────────────────┘     └────────┬────────┘
                                                          │
                           ┌──────────────────────────────┼──────────────────────────────┐
                           │                              │                              │
                    ┌──────▼──────┐              ┌───────▼───────┐             ┌────────▼────────┐
                    │  Redis      │              │  PostgreSQL   │             │  pandas         │
                    │  Cache      │              │  /TimescaleDB │             │  DataFrames     │
                    │  (TTL)      │              │  (upsert)     │             │  (canonical)    │
                    └─────────────┘              └───────────────┘             └─────────────────┘
```

## Installation

### Prerequisites

- Python 3.10+
- PostgreSQL 15+ with TimescaleDB extension
- Redis 6+

### Setup

```bash
# Install dependencies
pip install -r requirements.txt

# Start infrastructure (PostgreSQL + Redis)
docker-compose up -d

# Verify services are running
docker-compose ps
```

### Environment Variables

Create a `.env` file in the project root:

```env
# Database
DATABASE_URL=postgresql+asyncpg://postgres:postgres@localhost:5433/nepse_db

# Redis
REDIS_URL=redis://localhost:6379/0

# External API (optional - uses defaults if not set)
ALL_SCRAPER_BASE_URL=https://samirwagle.github.io/Nepse-All-Scraper/api
ALL_SCRAPER_CDN_URL=https://cdn.jsdelivr.net/gh/SamirWagle/Nepse-All-Scraper@main
```

## Usage

### Programmatic API

#### Fetch Instruments List

```python
from app.ingestion import HttpClient, get_instruments

http = HttpClient(base_url="https://your-api.com")
instruments_df = await get_instruments(http)

print(instruments_df.columns)
# ['symbol', 'name', 'sector', 'exchange', 'listing_date', 'metadata_json']
```

#### Fetch Historical OHLCV

```python
from app.ingestion import get_stock_history, normalize_history

# Fetch from API
df = await get_stock_history(
    http=http,
    symbol="NABIL",
    timeframe="1y",
    interval="1d",
    start_date="2023-01-01",
    end_date="2024-12-31",
)

# df is a canonical OHLCV DataFrame with:
# - DatetimeIndex in UTC named 'timestamp'
# - Columns: open, high, low, close, volume, turnover, adjusted_close, interval, symbol
# - Numeric dtypes: float64 for prices, int64 for volume

print(df.head())
```

#### Fetch Latest Prices

```python
from app.ingestion import get_latest_prices

prices_df = await get_latest_prices(http)

print(prices_df.columns)
# ['symbol', 'last_price', 'bid', 'ask', 'bid_size', 'ask_size', 'timestamp']
```

#### Fetch Order Book Depth

```python
from app.ingestion import get_stock_depth

depth = await get_stock_depth(http, symbol="NABIL")

print(depth)
# {
#   "symbol": "NABIL",
#   "timestamp": "2024-08-12T10:30:00Z",
#   "bids": [{"price": 550.0, "size": 100}, ...],
#   "asks": [{"price": 552.0, "size": 150}, ...],
#   "spread": 2.0
# }
```

#### Fetch Fundamentals/Parameters

```python
from app.ingestion import get_parameters

params = await get_parameters(http, symbol="NABIL")

print(params)
# {
#   "symbol": "NABIL",
#   "parameters": {"eps": 12.5, "pe_ratio": 15.0, ...},
#   "corporate_actions": [{"type": "dividend", "date": "2024-07-01", "details": {...}}]
# }
```

### Persistence

```python
from app.ingestion import persist_ohlcv, persist_snapshot

# Persist OHLCV DataFrame
rows = await persist_ohlcv(df, connection_url="postgresql://...")
print(f"Persisted {rows} rows")

# Persist latest prices snapshot
snapshot_rows = await persist_snapshot(prices_df, connection_url="postgresql://...")
```

### Caching

```python
from app.ingestion.cache import CacheManager, invalidate_cache

cache = CacheManager(redis_url="redis://localhost:6379/0")

# Cache history data (TTL: 1 hour by default)
await cache.set("history", df.to_dict(), symbol="NABIL", interval="1d")

# Retrieve cached data
cached = await cache.get("history", symbol="NABIL", interval="1d")

# Invalidate all cache for a symbol
deleted = await cache.invalidate_symbol("NABIL")

# Or use convenience function
await invalidate_cache(symbol="NABIL", key_type="history")
```

### CLI Commands

#### Backfill Historical Data

```bash
# Backfill NABIL history from 2020 to present
python -m app.ingestion.cli backfill \
    --symbol NABIL \
    --start 2020-01-01 \
    --end 2024-12-31 \
    --interval 1d \
    --db-url "postgresql://postgres:postgres@localhost:5433/nepse_db"
```

#### Poll Latest Prices (Real-time)

```bash
# Poll every 5 seconds, cache to Redis
python -m app.ingestion.cli poll-latest \
    --interval-seconds 5 \
    --db-url "postgresql://postgres:postgres@localhost:5433/nepse_db" \
    --redis-url "redis://localhost:6379/0" \
    --max-iterations 100
```

#### Reset Market Data

```bash
# Reset prices and clear all caches
python -m app.ingestion.cli reset \
    --db-url "postgresql://postgres:postgres@localhost:5433/nepse_db" \
    --redis-url "redis://localhost:6379/0"
```

## Canonical Data Schemas

### OHLCV DataFrame

| Index | Column | Type | Description |
|-------|--------|------|-------------|
| timestamp (DatetimeIndex, UTC) | open | float64 | Opening price |
| | high | float64 | High price |
| | low | float64 | Low price |
| | close | float64 | Closing price |
| | volume | int64/float64 | Traded volume |
| | turnover | float64 | Total turnover |
| | adjusted_close | float64 | Split/dividend adjusted close |
| | interval | str | Candle interval ('1d', '1w', '1m') |
| | symbol | str | Stock symbol |

### Latest Prices DataFrame

| Column | Type | Description |
|--------|------|-------------|
| symbol | str | Stock symbol |
| last_price | float64 | Last traded price |
| bid | float64 | Best bid price |
| ask | float64 | Best ask price |
| bid_size | int/None | Bid quantity |
| ask_size | int/None | Ask quantity |
| timestamp | str | ISO8601 UTC timestamp |

### Depth Response (JSON)

```json
{
  "symbol": "NABIL",
  "timestamp": "2024-08-12T10:30:00Z",
  "bids": [{"price": 550.0, "size": 100}],
  "asks": [{"price": 552.0, "size": 150}],
  "spread": 2.0
}
```

### Parameters Response (JSON)

```json
{
  "symbol": "NABIL",
  "parameters": {"eps": 12.5, "pe_ratio": 15.0},
  "corporate_actions": [
    {"type": "dividend", "date": "2024-07-01", "details": {"value": 1.0}}
  ]
}
```

## Testing

### Run Unit Tests

```bash
# Install test dependencies
pip install pytest pytest-asyncio

# Run all tests
pytest tests/test_ingestion.py -v

# Run specific test class
pytest tests/test_ingestion.py::TestNormalizeHistory -v
```

### Test Fixtures

Sample JSON fixtures for edge cases are located in `tests/fixtures/`:

- `history_empty.json` - Empty response
- `history_duplicate_ts.json` - Duplicate timestamps
- `history_out_of_order.json` - Non-monotonic timestamps
- `depth_empty_bids.json` - Empty order book
- `parameters_missing_fields.json` - Missing optional fields

## Logging & Metrics

### Structured Logging

All operations emit JSON-formatted logs:

```json
{"timestamp": "2024-08-12T10:30:00Z", "module": "app.ingestion.http_client", "level": "INFO", "message": "HTTP GET completed", "url": "...", "status": 200, "duration_ms": 125.5}
```

### Prometheus Metrics

Export these metrics for monitoring:

- `ingestion_rows_total{symbol}` - Total rows ingested per symbol
- `ingestion_errors_total` - Total ingestion errors
- `cache_hits_total` - Cache hit count
- `cache_misses_total` - Cache miss count
- `last_ingestion_timestamp{symbol}` - Last successful ingestion time

## Error Handling

All functions raise typed exceptions:

- `IngestionError` - Base exception for network/API errors
- `ValidationError` - Data validation failures

Example:

```python
from app.ingestion import HttpClient, get_stock_history, ValidationError, IngestionError

http = HttpClient(base_url="...")

try:
    df = await get_stock_history(http, symbol="INVALID")
except ValidationError as e:
    print(f"Invalid data: {e}")
except IngestionError as e:
    print(f"API error: {e}, status={e.status_code}")
```

## Integration with Existing Code

The ingestion layer integrates with existing market service:

```python
# In app/services/market_service.py
from app.ingestion import get_stock_history, persist_ohlcv

async def fetch_and_store_history(self, symbol: str):
    http = HttpClient(base_url=self.api_base_url)
    
    # Use new ingestion layer
    df = await get_stock_history(http, symbol=symbol)
    
    # Persist to DB
    await persist_ohlcv(df, db_session=self.db)
    
    return df.to_dict(orient="records")
```

## Troubleshooting

### Common Issues

1. **Connection refused to PostgreSQL**
   - Ensure Docker container is running: `docker-compose ps`
   - Check port mapping: `5433:5432` in docker-compose.yml

2. **Redis connection errors**
   - Verify Redis is accessible: `redis-cli ping`
   - Check REDIS_URL environment variable

3. **Empty responses from scrapers**
   - Check scraper endpoint availability
   - Review logs for HTTP status codes

### Debug Mode

Enable verbose logging:

```bash
export LOG_LEVEL=DEBUG
python -m app.ingestion.cli backfill --symbol NABIL --start 2024-01-01
```

## Next Steps (Phase 2 Handoff)

The following outputs are ready for Phase 2 (Indicators/Pattern Detection):

1. **OHLCV DataFrames**: Call `get_stock_history()` for canonical OHLCV ready for indicator calculation
2. **Latest Snapshots**: Call `get_latest_prices()` for real-time predictor updates
3. **Depth Data**: Call `get_stock_depth()` for volume profile analysis
4. **Fundamentals**: Call `get_parameters()` for fundamental analysis modules

Example handoff:

```python
# Phase 2: Indicator calculation
from app.ingestion import get_stock_history
from app.indicators import calculate_all  # Phase 2 module

df = await get_stock_history(http, symbol="NABIL")
indicators_df = calculate_all(df)  # Ready for ML models
```

## License

MIT License - See LICENSE file for details.
