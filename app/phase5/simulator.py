"""
Phase 5: Scenario Simulation Service
Runs stress tests and weight overrides against prediction engine
Returns stressed price paths, risk metrics, and scenario scores
"""
import math
import random
from datetime import datetime, timedelta
from typing import Dict, List, Optional
import numpy as np

# Macro scenario multipliers
SCENARIO_MULTIPLIERS = {
    "bull": {"momentum": 1.1, "volatility": 0.9, "drift": 0.001},
    "neutral": {"momentum": 1.0, "volatility": 1.0, "drift": 0.0},
    "bear": {"momentum": 0.8, "volatility": 1.2, "drift": -0.001},
    "crash": {"momentum": 0.6, "volatility": 1.6, "drift": -0.003}
}

def run_scenario_simulation(
    symbol: str,
    base_date: str,
    horizon_days: int,
    macro_scenario: str,
    weight_overrides: Dict[str, float],
    ensemble_mode: str = "hybrid",
    seed: Optional[int] = None,
    base_price: float = 545.0,
    base_volatility: float = 0.02
) -> Dict:
    """
    Run scenario simulation with stress tests.
    
    Args:
        symbol: Stock symbol
        base_date: Base date ISO string
        horizon_days: Simulation horizon in days
        macro_scenario: One of bull, neutral, bear, crash
        weight_overrides: User-specified weight overrides
        ensemble_mode: Prediction ensemble mode
        seed: Random seed for reproducibility
    
    Returns:
        Dict with stressed_price_path, risk_metrics, explainability
    """
    if seed is not None:
        random.seed(seed)
        np.random.seed(seed)
    
    # Get scenario multipliers
    mult = SCENARIO_MULTIPLIERS.get(macro_scenario, SCENARIO_MULTIPLIERS["neutral"])
    
    # Adjusted parameters
    adjusted_drift = mult["drift"] * mult["momentum"]
    adjusted_volatility = base_volatility * mult["volatility"]
    
    # Generate stressed price path using Geometric Brownian Motion
    stressed_path = []
    current_price = base_price
    base_dt = datetime.fromisoformat(base_date.replace('Z', '+00:00')) if 'T' in base_date else datetime.strptime(base_date, "%Y-%m-%d")
    
    for i in range(horizon_days):
        dt = base_dt + timedelta(days=i+1)
        
        # GBM: S(t+1) = S(t) * exp((drift - 0.5*vol^2) + vol*Z)
        z = np.random.normal(0, 1)
        current_price = current_price * math.exp((adjusted_drift - 0.5 * adjusted_volatility**2) + adjusted_volatility * z)
        
        stressed_path.append({
            "timestamp": dt.isoformat(),
            "price": round(current_price, 2)
        })
    
    # Calculate risk metrics from simulated path
    prices = [p["price"] for p in stressed_path]
    returns = [(prices[i] - prices[i-1]) / prices[i-1] for i in range(1, len(prices))]
    
    expected_return = sum(returns) / len(returns) if returns else 0.0
    volatility = np.std(returns) if len(returns) > 1 else adjusted_volatility
    
    # Max drawdown
    max_drawdown = 0.0
    peak = prices[0]
    for p in prices:
        if p > peak:
            peak = p
        drawdown = (peak - p) / peak
        if drawdown > max_drawdown:
            max_drawdown = drawdown
    
    # Probability of hitting stop loss (2% daily drop)
    prob_stop_loss = sum(1 for r in returns if r < -0.02) / len(returns) if returns else 0.0
    
    # Normalize weights
    total_weight = sum(weight_overrides.values()) if weight_overrides else 1.0
    normalized_weights = {k: v/total_weight for k, v in weight_overrides.items()} if weight_overrides else {"technical": 0.6, "momentum": 0.4}
    
    # Prediction score based on scenario
    base_score = 0.72 if macro_scenario in ["bull", "neutral"] else 0.34
    prediction_score = base_score * mult["momentum"]
    
    return {
        "symbol": symbol,
        "base_date": base_dt.isoformat(),
        "scenario": macro_scenario,
        "horizon_days": horizon_days,
        "prediction_score": round(prediction_score, 2),
        "stressed_price_path": stressed_path,
        "risk_metrics": {
            "expected_return": round(expected_return, 4),
            "volatility": round(volatility, 4),
            "max_drawdown": round(max_drawdown, 4),
            "probability_stop_loss": round(prob_stop_loss, 4)
        },
        "explainability": {
            "feature_weights": {
                **normalized_weights,
                "volatility_adjustment": round(mult["volatility"], 2)
            },
            "evidence": [
                f"Macro scenario: {macro_scenario}",
                f"Volatility multiplier: {mult['volatility']}",
                f"Momentum adjustment: {mult['momentum']}",
                f"Drift adjustment: {adjusted_drift}"
            ]
        },
        "meta": {
            "ensemble_mode": ensemble_mode,
            "seed": seed,
            "simulation_method": "geometric_brownian_motion"
        }
    }


def generate_stress_test_report(simulations: List[Dict]) -> Dict:
    """
    Generate comparative report across multiple scenarios.
    
    Args:
        simulations: List of simulation results
    
    Returns:
        Comparative report dict
    """
    report = {
        "scenarios_compared": len(simulations),
        "summary": {}
    }
    
    for sim in simulations:
        scenario = sim["scenario"]
        report["summary"][scenario] = {
            "prediction_score": sim["prediction_score"],
            "expected_return": sim["risk_metrics"]["expected_return"],
            "max_drawdown": sim["risk_metrics"]["max_drawdown"],
            "final_price": sim["stressed_price_path"][-1]["price"] if sim["stressed_price_path"] else None
        }
    
    return report
