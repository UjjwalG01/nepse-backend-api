"""
Phase 5: UI Helpers for Frontend Integration
Helpers for Simulator, Parameter Registry, and Backtest UIs
"""
from typing import Dict, List, Any
from datetime import datetime

def build_simulator_payload_from_ui(form_values: Dict[str, Any]) -> Dict:
    """
    Convert UI form values to simulator API payload.
    
    Args:
        form_values: Dict from frontend form with keys:
            - symbol: str
            - base_date: str (date picker)
            - horizon_days: int (slider)
            - macro_scenario: str (dropdown)
            - weight_overrides: dict (sliders per category)
            - ensemble_mode: str (toggle)
            - seed: int (optional, for reproducibility)
    
    Returns:
        Validated payload for POST /api/v1/scenario-simulation
    """
    # Extract and validate fields
    symbol = form_values.get("symbol")
    if not symbol:
        raise ValueError("Symbol is required")
    
    base_date = form_values.get("base_date")
    if not base_date:
        base_date = datetime.utcnow().strftime("%Y-%m-%d")
    
    horizon_days = int(form_values.get("horizon_days", 30))
    if not (1 <= horizon_days <= 365):
        raise ValueError("Horizon must be between 1 and 365 days")
    
    macro_scenario = form_values.get("macro_scenario", "neutral")
    valid_scenarios = ["bull", "neutral", "bear", "crash"]
    if macro_scenario not in valid_scenarios:
        raise ValueError(f"Invalid scenario. Must be one of {valid_scenarios}")
    
    # Normalize weights (ensure they sum to 1.0)
    weight_overrides = form_values.get("weight_overrides", {})
    total_weight = sum(weight_overrides.values())
    if total_weight > 0:
        weight_overrides = {k: v/total_weight for k, v in weight_overrides.items()}
    
    ensemble_mode = form_values.get("ensemble_mode", "hybrid")
    seed = form_values.get("seed")
    
    return {
        "symbol": symbol,
        "base_date": base_date,
        "horizon_days": horizon_days,
        "macro_scenario": macro_scenario,
        "weight_overrides": weight_overrides,
        "ensemble_mode": ensemble_mode,
        "seed": seed
    }


def format_stressed_path_for_chart(stressed_price_path: List[Dict]) -> Dict:
    """
    Format stressed price path for charting libraries (e.g., Chart.js, D3).
    
    Args:
        stressed_price_path: List of {timestamp, price} dicts
    
    Returns:
        Dict with labels (timestamps) and datasets for chart
    """
    labels = []
    prices = []
    
    for point in stressed_price_path:
        # Format timestamp for x-axis
        ts = point.get("timestamp", "")
        if "T" in ts:
            labels.append(ts.split("T")[0])  # Just date
        else:
            labels.append(ts)
        
        prices.append(point.get("price", 0))
    
    return {
        "labels": labels,
        "datasets": [
            {
                "label": "Stressed Price Path",
                "data": prices,
                "borderColor": "rgb(75, 192, 192)",
                "backgroundColor": "rgba(75, 192, 192, 0.2)",
                "tension": 0.1,
                "fill": True
            }
        ]
    }


def format_backtest_report_for_ui(report: Dict) -> Dict:
    """
    Format backtest report for UI display.
    
    Args:
        report: Full backtest report dict
    
    Returns:
        UI-friendly format with computed metrics
    """
    return {
        "summary": {
            "report_id": report.get("report_id"),
            "symbol": report.get("symbol"),
            "strategy": report.get("strategy"),
            "period": f"{report.get('start_date')} to {report.get('end_date')}",
            "status": report.get("status")
        },
        "metrics": {
            "signal_count": report.get("signal_count", 0),
            "win_rate": f"{report.get('win_rate', 0) * 100:.1f}%",
            "avg_return": f"{report.get('avg_return', 0) * 100:.2f}%",
            "median_return": f"{report.get('median_return', 0) * 100:.2f}%",
            "max_drawdown": f"{report.get('max_drawdown', 0) * 100:.1f}%",
            "sharpe_ratio": f"{report.get('sharpe_ratio', 0):.2f}"
        },
        "distribution": report.get("return_distribution", {}),
        "signals_sample": report.get("signals_sample", [])[:5]  # Top 5
    }


def format_parameter_list_for_ui(parameters: List[Dict]) -> List[Dict]:
    """
    Format parameter list for UI table display.
    
    Args:
        parameters: List of parameter definitions
    
    Returns:
        UI-friendly format with display fields
    """
    formatted = []
    for p in parameters:
        formatted.append({
            "id": p.get("id"),
            "name": p.get("name"),
            "category": p.get("category"),
            "type": p.get("type"),
            "default_weight": p.get("default_weight", 0),
            "refresh_interval": p.get("refresh_interval"),
            "last_updated": p.get("updated_at") or p.get("created_at"),
            "version": p.get("version", 1)
        })
    return formatted


def create_audit_log_entry(action: str, param_id: str, changes: Dict, 
                           user: str = "system") -> Dict:
    """
    Create formatted audit log entry for UI display.
    
    Args:
        action: CREATE, UPDATE, DELETE
        param_id: Parameter ID
        changes: Changed fields
        user: User identifier
    
    Returns:
        Formatted audit log entry
    """
    return {
        "timestamp": datetime.utcnow().isoformat(),
        "action": action,
        "param_id": param_id,
        "changes": changes,
        "user": user,
        "display_text": f"{user} {action.lower()}d parameter {param_id}"
    }
