# AlphaLens Phase 2: Feature Engineering and Pattern Detection

This module implements technical indicators, chart pattern detection, and feature engineering for the AlphaLens NEPSE prediction engine.

## Modules

### `indicators.py`
Technical indicator calculations with vectorized pandas/numpy operations:
- **Moving Averages**: SMA, EMA, WMA
- **Momentum**: RSI, MACD, Stochastic
- **Volatility**: ATR, Bollinger Bands, Keltner Channels
- **Volume**: OBV, CMF (Chaikin Money Flow)
- **Advanced**: Ichimoku Cloud, Heikin-Ashi, Renko charts

### `patterns.py`
Deterministic pattern detection algorithms:
- **Candlestick Patterns**: Doji, Hammer, Engulfing, Morning/Evening Star, etc.
- **Chart Patterns**: Head & Shoulders, Triangles, Double/Triple Tops & Bottoms
- **Continuation Patterns**: Flags, Pennants
- **Divergences**: RSI/MACD/OBV divergences

### `feature_engineering.py`
Feature matrix construction and signal aggregation:
- `build_indicator_matrix()` - Comprehensive indicator DataFrame
- `build_feature_vector()` - Single timestamp feature dict for ML
- `aggregate_signals()` - Signal summary for predictions

### `persistence.py`
Database storage and Redis caching:
- `persist_indicators()` - Store indicators to TimescaleDB
- `persist_patterns()` - Store pattern detections
- `invalidate_feature_cache()` - Clear cached features

### `utils.py`
Helper functions for data validation, normalization, and transformation.

## Usage Examples

```python
import pandas as pd
from app.features.indicators import calculate_sma, calculate_rsi, calculate_macd
from app.features.patterns import detect_candlestick_patterns
from app.features.feature_engineering import build_indicator_matrix, aggregate_signals

# Load OHLCV data (from Phase 1 ingestion)
df = ...  # DataFrame with columns: open, high, low, close, volume

# Calculate individual indicators
sma_20 = calculate_sma(df, window=20)
rsi = calculate_rsi(df, period=14)
macd_df = calculate_macd(df)

# Build comprehensive indicator matrix
indicators_df = build_indicator_matrix(df)

# Detect patterns
patterns = detect_candlestick_patterns(df, lookback=50)

# Aggregate signals for prediction
summary = aggregate_signals(indicators_df, patterns)
print(f"Direction: {summary['direction']}, Confidence: {summary['confidence']}")
```

## API Endpoints (to be implemented in Phase 3)

- `GET /api/v1/indicators/{symbol}` - Return indicators DataFrame
- `GET /api/v1/patterns/{symbol}` - Return detected patterns
- `GET /api/v1/features/{symbol}` - Return latest feature vector

## Testing

Run tests with pytest:

```bash
cd /workspace
python -m pytest tests/features/test_features.py -v
```

## Data Contracts

### Input (from Phase 1)
- Canonical OHLCV DataFrame indexed by UTC timestamp
- Columns: `open`, `high`, `low`, `close`, `volume`, `symbol`, `interval`

### Output Indicators DataFrame
- Indexed by timestamp
- Columns: `sma_20`, `sma_50`, `ema_12`, `ema_26`, `rsi_14`, `macd`, `macd_signal`, `atr_14`, `bollinger_upper`, `bollinger_lower`, `obv`, etc.

### Output Pattern List
```json
[
  {
    "pattern_name": "BullishEngulfing",
    "start": "2024-01-15T00:00:00Z",
    "end": "2024-01-16T00:00:00Z",
    "confidence": 0.75,
    "meta": {"engulf_ratio": 1.5, "prev_body": 2.3, "current_body": 3.5}
  }
]
```

## Configuration

Indicator calculation parameters can be customized via config dict:

```python
config = {
    "sma_windows": [20, 50, 200],
    "ema_windows": [12, 26, 50],
    "rsi_period": 14,
    "macd_params": {"fast": 12, "slow": 26, "signal": 9},
    "atr_period": 14,
    "bollinger_window": 20,
    "bollinger_k": 2.0,
}
indicators_df = build_indicator_matrix(df, config=config)
```

## Dependencies

- pandas
- numpy
- Phase 1 ingestion modules (for persistence/caching)
