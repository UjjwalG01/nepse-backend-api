"""
Pydantic Schemas for AlphaLens API
Defines request/response contracts for all endpoints
"""
from pydantic import BaseModel, Field, validator
from typing import List, Dict, Any, Optional
from datetime import datetime

# --- Common Types ---
class TimestampMixin(BaseModel):
    timestamp: datetime = Field(..., description="UTC timestamp")

# --- Market Data Schemas ---
class StockInstrument(BaseModel):
    symbol: str
    name: str
    sector: str
    exchange: str
    listing_date: Optional[str] = None
    metadata_json: Optional[Dict[str, Any]] = None

class OHLCVPoint(BaseModel):
    timestamp: datetime
    open: float
    high: float
    low: float
    close: float
    volume: int
    turnover: Optional[float] = None
    adjusted_close: Optional[float] = None
    interval: str
    symbol: str

class PriceSnapshot(BaseModel):
    symbol: str
    last_price: float
    bid: Optional[float] = None
    ask: Optional[float] = None
    bid_size: Optional[int] = None
    ask_size: Optional[int] = None
    timestamp: datetime

class OrderBookDepth(BaseModel):
    symbol: str
    timestamp: datetime
    bids: List[Dict[str, float]]  # [{price, size}]
    asks: List[Dict[str, float]]  # [{price, size}]
    spread: float

class ParameterValues(BaseModel):
    symbol: str
    parameters: Dict[str, Any]
    corporate_actions: List[Dict[str, Any]]

# --- Feature & Pattern Schemas ---
class IndicatorRow(TimestampMixin):
    symbol: str
    interval: str
    # Dynamic columns added via __init__ or extra='allow'
    class Config:
        extra = 'allow'

class PatternSignal(BaseModel):
    symbol: str
    pattern_name: str
    start: datetime
    end: datetime
    confidence: float = Field(..., ge=0.0, le=1.0)
    meta: Dict[str, Any] = {}

class FeatureVector(BaseModel):
    symbol: str
    timestamp: datetime
    features: Dict[str, float]
    aggregate_signal: Dict[str, Any]

# --- Prediction Schemas ---
class SignalGroup(BaseModel):
    value: str
    weight: float
    evidence: List[str]

class PredictionResponse(BaseModel):
    symbol: str
    timestamp: datetime
    prediction_horizon_days: int
    direction: str  # bullish, bearish, neutral
    confidence: float = Field(..., ge=0.0, le=1.0)
    score: int = Field(..., ge=0, le=100)
    signals: Dict[str, Any]
    targets: Dict[str, float]
    risk: Dict[str, float]
    explainability: Dict[str, Any]
    meta: Dict[str, str]

class MarketSummary(BaseModel):
    timestamp: datetime
    tracked_instruments: int
    advancing: int
    declining: int
    unchanged: int
    avg_confidence: float
    top_predictions: List[Dict[str, Any]]

# --- Simulation Schemas ---
class ScenarioRequest(BaseModel):
    symbol: str
    base_date: datetime
    horizon_days: int = Field(..., ge=1, le=365)
    macro_scenario: str = Field(..., pattern="^(bull|neutral|bear|crash)$")
    weight_overrides: Dict[str, float] = {}
    ensemble_mode: str = "hybrid"
    seed: Optional[int] = None

class StressedPricePoint(BaseModel):
    timestamp: datetime
    price: float

class RiskMetrics(BaseModel):
    expected_return: float
    volatility: float
    max_drawdown: float
    probability_stop_loss: float

class ScenarioResponse(BaseModel):
    symbol: str
    base_date: datetime
    scenario: str
    horizon_days: int
    prediction_score: float
    stressed_price_path: List[StressedPricePoint]
    risk_metrics: RiskMetrics
    explainability: Dict[str, Any]

# --- Parameter Registry Schemas ---
class ParameterDefinition(BaseModel):
    id: str
    name: str
    type: str
    source: str
    refresh_interval: str
    default_weight: float
    category: str
    metadata: Dict[str, Any] = {}

class ParameterUpdate(BaseModel):
    default_weight: Optional[float] = None
    refresh_interval: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None

# --- Backtest Schemas ---
class BacktestRequest(BaseModel):
    symbol: str
    start: datetime
    end: datetime
    horizon_days: int
    strategy: str  # e.g., "pattern:HeadAndShoulders"
    transaction_costs: float = 0.001  # 0.1%

class BacktestReport(BaseModel):
    report_id: str
    signal_count: int
    win_rate: float
    avg_return: float
    median_return: float
    max_drawdown: float
    sharpe_ratio: Optional[float] = None
    return_distribution: Dict[str, float] = {}

# --- Orchestrator Schemas ---
class JobStatus(BaseModel):
    job_id: str
    status: str  # pending, running, completed, failed, cancelled
    task_type: str
    created_at: datetime
    updated_at: Optional[datetime] = None
    result: Optional[Dict[str, Any]] = None
    error: Optional[str] = None

# --- Error Envelope ---
class ErrorResponse(BaseModel):
    error: Dict[str, Any]  # {code, message, details}
