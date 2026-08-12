"""
Phase 5: API Routes for Scenario Simulation
Endpoint: scenario-simulation
"""
from fastapi import APIRouter, HTTPException
from datetime import datetime
import random
import math

router = APIRouter()

@router.post("/scenario-simulation", response_model=dict, tags=["Simulation"])
async def api_post_scenario_simulation(payload: dict):
    """
    Run scenario simulation with stress tests and weight overrides.
    Returns stressed price path, risk metrics, and explainability.
    """
    symbol = payload.get("symbol")
    base_date_str = payload.get("base_date")
    horizon_days = payload.get("horizon_days", 30)
    macro_scenario = payload.get("macro_scenario", "neutral")
    weight_overrides = payload.get("weight_overrides", {})
    seed = payload.get("seed")
    
    if not symbol:
        raise HTTPException(status_code=400, detail="symbol is required")
    
    # Set seed for reproducibility
    if seed is not None:
        random.seed(seed)
    
    # Macro scenario multipliers
    scenario_multipliers = {
        "bull": {"momentum": 1.1, "volatility": 0.9},
        "neutral": {"momentum": 1.0, "volatility": 1.0},
        "bear": {"momentum": 0.8, "volatility": 1.2},
        "crash": {"momentum": 0.6, "volatility": 1.6}
    }
    
    mult = scenario_multipliers.get(macro_scenario, {"momentum": 1.0, "volatility": 1.0})
    
    # Generate stressed price path using Geometric Brownian Motion
    base_price = 545.0  # In production: fetch from latest snapshot
    drift = 0.0005 * mult["momentum"]  # Daily drift
    volatility = 0.02 * mult["volatility"]  # Daily volatility
    
    stressed_path = []
    current_price = base_price
    base_dt = datetime.fromisoformat(base_date_str.replace('Z', '+00:00')) if base_date_str else datetime.utcnow()
    
    for i in range(horizon_days):
        dt = base_dt.timestamp() + (i + 1) * 86400
        timestamp = datetime.fromtimestamp(dt).isoformat()
        
        # GBM: S(t+1) = S(t) * exp((drift - 0.5*vol^2) + vol*Z)
        z = random.gauss(0, 1)
        current_price = current_price * math.exp((drift - 0.5 * volatility**2) + volatility * z)
        
        stressed_path.append({
            "timestamp": timestamp,
            "price": round(current_price, 2)
        })
    
    # Calculate risk metrics from simulated path
    prices = [p["price"] for p in stressed_path]
    returns = [(prices[i] - prices[i-1]) / prices[i-1] for i in range(1, len(prices))]
    
    expected_return = sum(returns) / len(returns) if returns else 0.0
    max_drawdown = 0.0
    peak = prices[0]
    for p in prices:
        if p > peak:
            peak = p
        drawdown = (peak - p) / peak
        if drawdown > max_drawdown:
            max_drawdown = drawdown
    
    prob_stop_loss = sum(1 for r in returns if r < -0.02) / len(returns) if returns else 0.0
    
    return {
        "symbol": symbol,
        "base_date": base_dt.isoformat(),
        "scenario": macro_scenario,
        "horizon_days": horizon_days,
        "prediction_score": 0.34 if macro_scenario == "bear" else 0.72,
        "stressed_price_path": stressed_path,
        "risk_metrics": {
            "expected_return": round(expected_return, 4),
            "volatility": round(volatility, 4),
            "max_drawdown": round(max_drawdown, 4),
            "probability_stop_loss": round(prob_stop_loss, 4)
        },
        "explainability": {
            "feature_weights": {
                "momentum": weight_overrides.get("momentum", 0.25) * mult["momentum"],
                "technical": weight_overrides.get("technical", 0.30),
                "volatility_adjustment": mult["volatility"]
            },
            "evidence": [
                f"Macro scenario: {macro_scenario}",
                f"Volatility multiplier: {mult['volatility']}",
                f"Momentum adjustment: {mult['momentum']}"
            ]
        }
    }
