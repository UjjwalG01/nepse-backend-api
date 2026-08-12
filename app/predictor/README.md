# AlphaLens Phase 3: Signal Aggregation and Prediction Engine

Production-grade prediction engine that aggregates indicators and pattern signals into actionable predictions with deterministic confidence scoring, ensemble modes, and risk management.

## Overview

Phase 3 consumes outputs from Phase 1 (canonical OHLCV, snapshots) and Phase 2 (indicators, patterns) to generate:
- **Predictions** with direction, confidence scores (0-1), and targets
- **Explainability** showing feature weights and signal contributions
- **Risk metrics** including stop-loss and position sizing
- **Backtesting** performance analysis

## Modules

### `predictor.py` - Main Prediction Engine
- `aggregate_signals_for_timestamp()` - Generate prediction for a specific timestamp
- `generate_prediction_series()` - Generate predictions across time for backtesting
- `get_market_summary()` - Market-wide aggregation

### `scoring.py` - Confidence Scoring
- `compute_confidence()` - Logistic calibration combining signal scores, historical performance, volatility
- `compute_trend_score()` - From moving averages and ADX
- `compute_momentum_score()` - From RSI, MACD, Stochastic
- `compute_volume_score()` - From OBV, CMF, volume spikes
- `compute_pattern_score()` - Aggregated from Phase 2 patterns
- `compute_volatility_factor()` - From ATR and Bollinger width

### `ensembler.py` - Ensemble Modes
- `ensemble_predictions()` - Combine rule, ML, statistical predictions
- Supports modes: `rule`, `ml`, `statistical`, `hybrid`, `ensemble`
- `apply_scenario_simulation()` - Stress testing with weight/macro overrides

### `risk.py` - Risk Management
- `compute_risk_targets()` - Stop loss, position size, target levels
- `compute_bearish_risk_targets()` - For short positions
- `adjust_position_by_confidence()` - Dynamic sizing based on confidence
- `calculate_max_drawdown()` - Maximum equity drawdown
- `calculate_sharpe_ratio()` - Risk-adjusted returns

### `backtest.py` - Backtesting
- `backtest_signals()` - Evaluate predictions against actual prices
- `backtest_report()` - Comprehensive performance report
- Metrics: win_rate, avg_return, max_drawdown, Sharpe ratio

### `api.py` - FastAPI Endpoints
- `GET /api/v1/predict/{symbol}` - Single symbol prediction
- `GET /api/v1/market-summary` - Market-wide summary
- `GET /api/v1/prediction-history/{symbol}` - Historical predictions
- `POST /api/v1/scenario-simulation` - Scenario stress testing
- `GET /api/v1/backtest/{symbol}` - Backtest report

## Configuration

Edit `config.py` to customize:

```python
# Signal weights (must sum to 1.0)
SIGNAL_WEIGHTS = {
    "trend": 0.30,
    "momentum": 0.25,
    "volume": 0.15,
    "patterns": 0.20,
    "fundamentals": 0.10,
}

# Ensemble weights
DEFAULT_ENSEMBLE_WEIGHTS = {
    "rule": 0.6,
    "ml": 0.4,
}

# Confidence calibration: C = sigmoid(a*R - b*V)
CONFIDENCE_CALIBRATION = {
    "a": 5.0,  # Raw score scaling
    "b": 2.0,  # Volatility penalty
}

# Risk defaults
RISK_DEFAULTS = {
    "atr_stop_multiplier": 2.0,
    "position_size_base_pct": 2.0,
    "min_confidence_for_trade": 0.55,
}
```

## Usage Examples

### Generate Prediction

```python
from app.predictor import aggregate_signals_for_timestamp
import pandas as pd

# Prepare inputs from Phase 1 and Phase 2
indicators_df = pd.DataFrame({...})  # From Phase 2
patterns = [...]  # From Phase 2
snapshot = {"last_price": 550.0}  # From Phase 1
params = {"parameters": {"eps": 12.5}}  # From Phase 1

prediction = aggregate_signals_for_timestamp(
    symbol="NABIL",
    timestamp=pd.Timestamp("2024-01-15"),
    indicators_df=indicators_df,
    patterns=patterns,
    snapshot=snapshot,
    params=params,
    config={"horizon_days": 5, "engine_mode": "hybrid"}
)

print(prediction)
```

### Run Backtest

```python
from app.predictor.backtest import backtest_signals
import pandas as pd

predictions = [
    {"timestamp": "2024-01-01", "direction": "bullish", "confidence": 0.7},
    {"timestamp": "2024-01-05", "direction": "bearish", "confidence": 0.6},
]

price_df = pd.DataFrame({...})  # OHLCV data

report = backtest_signals(
    symbol="NABIL",
    predictions=predictions,
    price_df=price_df,
    horizon_days=5
)

print(f"Win rate: {report['win_rate']:.2%}")
print(f"Sharpe ratio: {report['sharpe_ratio']:.2f}")
```

### Ensemble Predictions

```python
from app.predictor.ensembler import ensemble_predictions

rule_pred = {"direction": "bullish", "confidence": 0.70, ...}
ml_pred = {"direction": "bearish", "confidence": 0.60, ...}

# Hybrid mode (60% rule, 40% ML)
combined = ensemble_predictions(
    rule_pred=rule_pred,
    ml_pred=ml_pred,
    mode="hybrid",
    weights={"rule": 0.6, "ml": 0.4}
)
```

### Scenario Simulation

```python
from app.predictor.ensembler import apply_scenario_simulation

base_prediction = {...}

# Apply 2x volatility shock
scenario = {"volatility_shock": 2.0}
simulated = apply_scenario_simulation(base_prediction, scenario)

# Apply macro factors
scenario = {
    "macro_factors": {
        "interest_rates": -0.5,  # Negative impact
        "gdp_growth": 0.3,       # Positive impact
    }
}
simulated = apply_scenario_simulation(base_prediction, scenario)
```

## API Endpoints

### Get Prediction
```bash
curl "http://localhost:8000/api/v1/predict/NABIL?horizon=5&mode=hybrid"
```

### Get Market Summary
```bash
curl "http://localhost:8000/api/v1/market-summary?horizon=5&symbols=NABIL,NICA,NTC"
```

### Get Prediction History
```bash
curl "http://localhost:8000/api/v1/prediction-history/NABIL?start=2024-01-01&end=2024-12-31&horizon=5"
```

### Run Scenario Simulation
```bash
curl -X POST "http://localhost:8000/api/v1/scenario-simulation" \
  -H "Content-Type: application/json" \
  -d '{"symbol":"NABIL","horizon":5,"scenario_overrides":{"volatility_shock":2.0}}'
```

### Get Backtest Report
```bash
curl "http://localhost:8000/api/v1/backtest/NABIL?start=2024-01-01&end=2024-12-31&horizon=5"
```

## Output Schema

### Prediction JSON
```json
{
  "symbol": "NABIL",
  "timestamp": "2024-01-15T00:00:00Z",
  "prediction_horizon_days": 5,
  "direction": "bullish",
  "confidence": 0.82,
  "score": 82,
  "signals": {
    "trend": {"value": "up", "weight": 0.3, "evidence": ["sma20>sma50"]},
    "momentum": {"value": "bullish", "weight": 0.25, "evidence": ["rsi14=64"]},
    "patterns": [{"name": "BullishEngulfing", "confidence": 0.7}],
    "volume": {"value": "confirming", "weight": 0.15, "evidence": ["obv_rising"]},
    "volatility": {"atr": 12.5, "bollinger_width": 0.042}
  },
  "targets": {"near": 560.0, "mid": 575.0, "far": 600.0},
  "risk": {"stop_loss": 540.0, "position_size_pct": 2.1},
  "explainability": {
    "feature_weights": {"trend_score": 0.35, "momentum_score": 0.28},
    "signal_contributions": {"trend": 0.65, "momentum": 0.58}
  },
  "meta": {
    "model_version": "v0.3-rule-hybrid",
    "engine_mode": "hybrid",
    "computation_time_ms": 15.2
  }
}
```

### Backtest Report
```json
{
  "symbol": "NABIL",
  "signal_count": 45,
  "win_rate": 0.644,
  "avg_return": 0.0234,
  "median_return": 0.0189,
  "total_return": 0.1523,
  "annualized_return": 0.1847,
  "max_drawdown": 0.0823,
  "sharpe_ratio": 1.42,
  "by_confidence": {
    "0.7-1.0": {"count": 18, "win_rate": 0.722}
  },
  "by_direction": {
    "bullish": {"count": 30, "win_rate": 0.667, "avg_return": 0.0256}
  }
}
```

## Testing

Run all Phase 3 tests:
```bash
pytest tests/predictor/test_predictor.py -v
```

Expected output:
```
================== 18 passed ==================
```

## Monitoring & Metrics

Prometheus metrics exposed:
- `predictions_generated_total{symbol}` - Total predictions generated
- `prediction_confidence_histogram` - Confidence distribution
- `prediction_latency_seconds` - Computation time
- `backtest_runs_total` - Backtest executions

Structured JSON logs include:
- `module` - Predictor module name
- `symbol` - Stock symbol
- `operation` - Operation type
- `duration_ms` - Execution time
- `status` - Success/failure

## Integration Points

### Phase 1 Inputs
- OHLCV DataFrame (indexed by timestamp, UTC)
- Latest price snapshot
- Fundamental parameters

### Phase 2 Inputs
- Indicators DataFrame (SMA, EMA, RSI, MACD, ATR, etc.)
- Pattern list with confidences

### Frontend Consumption
- `/predict/{symbol}` → Instrument page signals
- `/market-summary` → Dashboard overview
- `/prediction-history/{symbol}` → Timeline charts

## Acceptance Criteria

✅ All 18 unit tests pass  
✅ Deterministic outputs (same input → same output)  
✅ Confidence scores in [0,1] range  
✅ Explainability metadata included  
✅ API endpoints return valid JSON schemas  
✅ Backtest computes all required metrics  

## Next Steps

1. **ML Model Integration**: Train LightGBM/XGBoost model on Phase 2 features
2. **Database Persistence**: Store predictions in `predictions` table
3. **Redis Caching**: Cache predictions with TTL per symbol/horizon/mode
4. **Real-time Updates**: Integrate with Phase 1 polling for live predictions
5. **Alerting**: Set up alerts for confidence drops, model drift
