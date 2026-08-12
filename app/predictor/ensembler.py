"""
AlphaLens Predictor - Ensembler Module

Combines predictions from rule-based, statistical, and ML models into ensemble predictions.
Supports multiple ensemble modes: rule, statistical, ml, hybrid, ensemble.
"""

from typing import Dict, List, Optional
import logging

logger = logging.getLogger(__name__)


def ensemble_predictions(
    rule_pred: Optional[Dict] = None,
    ml_pred: Optional[Dict] = None,
    stat_pred: Optional[Dict] = None,
    mode: str = "hybrid",
    weights: Optional[Dict[str, float]] = None,
) -> Dict:
    """
    Combine multiple prediction sources into final prediction.
    
    Args:
        rule_pred: Prediction from rule-based engine
        ml_pred: Prediction from ML model
        stat_pred: Prediction from statistical model
        mode: Ensemble mode - 'rule', 'ml', 'statistical', 'hybrid', 'ensemble'
        weights: Custom weights for combining predictions
        
    Returns:
        Combined prediction dict
    """
    from .config import DEFAULT_ENSEMBLE_WEIGHTS, ENSEMBLE_MODES
    
    if mode not in ENSEMBLE_MODES:
        logger.warning(f"Unknown ensemble mode '{mode}', defaulting to 'rule'")
        mode = "rule"
    
    # Use default weights or custom weights
    if weights is None:
        weights = DEFAULT_ENSEMBLE_WEIGHTS.copy()
    
    # Filter available predictions
    available_preds = {}
    if rule_pred is not None:
        available_preds["rule"] = rule_pred
    if ml_pred is not None:
        available_preds["ml"] = ml_pred
    if stat_pred is not None:
        available_preds["statistical"] = stat_pred
    
    if not available_preds:
        logger.error("No predictions available for ensembling")
        return _create_empty_prediction(mode)
    
    # Handle different modes
    if mode == "rule":
        return rule_pred if rule_pred else _create_empty_prediction(mode)
    
    elif mode == "ml":
        return ml_pred if ml_pred else _create_empty_prediction(mode)
    
    elif mode == "statistical":
        return stat_pred if stat_pred else _create_empty_prediction(mode)
    
    elif mode == "hybrid":
        # Combine rule and ML with configured weights
        if rule_pred and ml_pred:
            return _combine_two_predictions(
                rule_pred, ml_pred,
                weights.get("rule", 0.6), weights.get("ml", 0.4)
            )
        elif rule_pred:
            return rule_pred
        elif ml_pred:
            return ml_pred
        else:
            return _create_empty_prediction(mode)
    
    elif mode == "ensemble":
        # Combine all available predictions weighted
        return _combine_all_predictions(available_preds, weights)
    
    return _create_empty_prediction(mode)


def _combine_two_predictions(
    pred1: Dict,
    pred2: Dict,
    weight1: float,
    weight2: float,
) -> Dict:
    """Combine two predictions using weighted average."""
    # Normalize weights
    total_weight = weight1 + weight2
    if total_weight > 0:
        w1 = weight1 / total_weight
        w2 = weight2 / total_weight
    else:
        w1 = w2 = 0.5
    
    # Extract confidences
    conf1 = pred1.get("confidence", 0.5)
    conf2 = pred2.get("confidence", 0.5)
    
    # Weighted average confidence
    combined_confidence = (w1 * conf1) + (w2 * conf2)
    
    # Determine direction (majority vote weighted by confidence)
    dir1 = pred1.get("direction", "neutral")
    dir2 = pred2.get("direction", "neutral")
    
    if dir1 == dir2:
        combined_direction = dir1
    elif dir1 == "neutral":
        combined_direction = dir2
    elif dir2 == "neutral":
        combined_direction = dir1
    else:
        # Opposing directions - use confidence-weighted decision
        score1 = conf1 if dir1 == "bullish" else -conf1
        score2 = conf2 if dir2 == "bullish" else -conf2
        combined_score = (w1 * score1) + (w2 * score2)
        
        if combined_score > 0.05:
            combined_direction = "bullish"
        elif combined_score < -0.05:
            combined_direction = "bearish"
        else:
            combined_direction = "neutral"
    
    # Combine scores (0-100 scale)
    score1 = pred1.get("score", conf1 * 100)
    score2 = pred2.get("score", conf2 * 100)
    combined_score = round((w1 * score1) + (w2 * score2))
    
    # Merge evidence
    evidence1 = pred1.get("signals", {})
    evidence2 = pred2.get("signals", {})
    combined_signals = _merge_signals(evidence1, evidence2)
    
    # Merge feature weights for explainability
    fw1 = pred1.get("explainability", {}).get("feature_weights", {})
    fw2 = pred2.get("explainability", {}).get("feature_weights", {})
    combined_feature_weights = _merge_feature_weights(fw1, fw2, w1, w2)
    
    # Build result - use pred1 as base and override with combined values
    result = pred1.copy()
    result["confidence"] = round(combined_confidence, 3)
    result["score"] = combined_score
    result["direction"] = combined_direction
    result["signals"] = combined_signals
    result["explainability"] = {
        "feature_weights": combined_feature_weights,
        "ensemble_method": "weighted_average",
        "weights_used": {"pred1": round(w1, 2), "pred2": round(w2, 2)},
    }
    result["meta"] = pred1.get("meta", {})
    result["meta"]["ensemble_mode"] = "hybrid"
    result["meta"]["contributing_models"] = ["rule", "ml"]
    
    return result


def _combine_all_predictions(
    predictions: Dict[str, Dict],
    weights: Dict[str, float],
) -> Dict:
    """Combine all available predictions using weighted average."""
    if not predictions:
        return _create_empty_prediction("ensemble")
    
    # Normalize weights for available predictions
    available_weights = {}
    total_weight = 0.0
    
    for key in predictions.keys():
        w = weights.get(key, 1.0 / len(predictions))
        available_weights[key] = w
        total_weight += w
    
    if total_weight > 0:
        available_weights = {k: v / total_weight for k, v in available_weights.items()}
    
    # Weighted average of confidences
    weighted_confidence = 0.0
    weighted_score = 0.0
    direction_votes = {"bullish": 0.0, "bearish": 0.0, "neutral": 0.0}
    
    all_feature_weights = {}
    all_signals = {}
    
    for key, pred in predictions.items():
        w = available_weights.get(key, 1.0 / len(predictions))
        
        conf = pred.get("confidence", 0.5)
        score = pred.get("score", conf * 100)
        direction = pred.get("direction", "neutral")
        
        weighted_confidence += w * conf
        weighted_score += w * score
        direction_votes[direction] += w
        
        # Collect feature weights
        fw = pred.get("explainability", {}).get("feature_weights", {})
        for feat, weight in fw.items():
            if feat not in all_feature_weights:
                all_feature_weights[feat] = 0.0
            all_feature_weights[feat] += w * weight
        
        # Collect signals
        signals = pred.get("signals", {})
        for sig_key, sig_val in signals.items():
            if sig_key not in all_signals:
                all_signals[sig_key] = []
            all_signals[sig_key].append(sig_val)
    
    # Determine direction by weighted vote
    max_votes = max(direction_votes.values())
    if max_votes > 0:
        combined_direction = [d for d, v in direction_votes.items() if v == max_votes][0]
    else:
        combined_direction = "neutral"
    
    # Normalize feature weights
    total_fw = sum(all_feature_weights.values())
    if total_fw > 0:
        all_feature_weights = {k: round(v / total_fw, 3) for k, v in all_feature_weights.items()}
    
    # Build result
    base_pred = list(predictions.values())[0]  # Use first as template
    
    result = base_pred.copy()
    result["confidence"] = round(weighted_confidence, 3)
    result["score"] = round(weighted_score)
    result["direction"] = combined_direction
    result["signals"] = all_signals
    result["explainability"] = {
        "feature_weights": all_feature_weights,
        "ensemble_method": "weighted_vote",
        "weights_used": {k: round(v, 2) for k, v in available_weights.items()},
    }
    result["meta"] = base_pred.get("meta", {})
    result["meta"]["ensemble_mode"] = "ensemble"
    result["meta"]["contributing_models"] = list(predictions.keys())
    
    return result


def _merge_signals(signals1: Dict, signals2: Dict) -> Dict:
    """Merge signal dictionaries from two predictions."""
    merged = {}
    
    # Get all keys
    all_keys = set(signals1.keys()) | set(signals2.keys())
    
    for key in all_keys:
        val1 = signals1.get(key)
        val2 = signals2.get(key)
        
        if val1 is None:
            merged[key] = val2
        elif val2 is None:
            merged[key] = val1
        elif isinstance(val1, dict) and isinstance(val2, dict):
            # Merge dicts
            merged[key] = {**val1, **val2}
        elif isinstance(val1, list) and isinstance(val2, list):
            # Combine lists, deduplicate
            merged[key] = val1 + [x for x in val2 if x not in val1]
        else:
            # Prefer non-neutral/non-null value
            merged[key] = val2 if val2 not in [None, "neutral"] else val1
    
    return merged


def _merge_feature_weights(
    fw1: Dict[str, float],
    fw2: Dict[str, float],
    w1: float,
    w2: float,
) -> Dict[str, float]:
    """Merge feature weight dictionaries with weighting."""
    merged = {}
    all_features = set(fw1.keys()) | set(fw2.keys())
    
    for feat in all_features:
        val1 = fw1.get(feat, 0.0)
        val2 = fw2.get(feat, 0.0)
        merged[feat] = round((w1 * val1) + (w2 * val2), 3)
    
    # Normalize
    total = sum(merged.values())
    if total > 0:
        merged = {k: round(v / total, 3) for k, v in merged.items()}
    
    return merged


def _create_empty_prediction(mode: str) -> Dict:
    """Create an empty prediction dict when no data available."""
    return {
        "symbol": "UNKNOWN",
        "timestamp": None,
        "prediction_horizon_days": 5,
        "direction": "neutral",
        "confidence": 0.0,
        "score": 0,
        "signals": {},
        "targets": {},
        "risk": {},
        "explainability": {
            "feature_weights": {},
            "ensemble_method": mode,
        },
        "meta": {
            "model_version": f"v0.3-{mode}",
            "engine_mode": mode,
            "data_version": "unavailable",
            "error": "No predictions available",
        },
    }


def apply_scenario_simulation(
    base_prediction: Dict,
    scenario_overrides: Dict,
) -> Dict:
    """
    Apply scenario simulation to a base prediction.
    
    Scenario overrides can include:
    - weight_adjustments: Dict of signal group -> weight adjustment
    - volatility_shock: Multiplier for volatility (e.g., 2.0 = 2x volatility)
    - macro_factors: Dict of macro factor impacts
    
    Returns simulated prediction with stressed values.
    """
    import copy
    
    simulated = copy.deepcopy(base_prediction)
    
    # Apply weight adjustments
    if "weight_adjustments" in scenario_overrides:
        current_signals = simulated.get("signals", {})
        for group, adjustment in scenario_overrides["weight_adjustments"].items():
            if group in current_signals:
                current_weight = current_signals[group].get("weight", 0.0)
                new_weight = current_weight * adjustment
                current_signals[group]["weight"] = round(new_weight, 2)
                current_signals[group]["scenario_adjusted"] = True
        
        simulated["signals"] = current_signals
        simulated["meta"]["scenario_applied"] = True
        simulated["meta"]["scenario_type"] = "weight_adjustment"
    
    # Apply volatility shock
    if "volatility_shock" in scenario_overrides:
        shock_multiplier = scenario_overrides["volatility_shock"]
        
        # Increase ATR and Bollinger width in volatility signal
        if "volatility" in simulated.get("signals", {}):
            vol_signal = simulated["signals"]["volatility"]
            if "atr" in vol_signal:
                vol_signal["atr"] = vol_signal["atr"] * shock_multiplier
            if "bollinger_width" in vol_signal:
                vol_signal["bollinger_width"] = vol_signal["bollinger_width"] * shock_multiplier
            
            # Reduce confidence due to higher volatility
            base_confidence = simulated.get("confidence", 0.5)
            volatility_penalty = min(0.3, (shock_multiplier - 1.0) * 0.15)
            simulated["confidence"] = round(max(0.0, base_confidence - volatility_penalty), 3)
            simulated["score"] = round(simulated["confidence"] * 100)
        
        simulated["meta"]["volatility_shock"] = shock_multiplier
    
    # Apply macro factors
    if "macro_factors" in scenario_overrides:
        macro_impact = 0.0
        for factor, impact in scenario_overrides["macro_factors"].items():
            # Impact ranges from -1.0 (very negative) to +1.0 (very positive)
            macro_impact += impact
        
        # Adjust direction and confidence based on macro impact
        if abs(macro_impact) > 0.3:
            base_confidence = simulated.get("confidence", 0.5)
            if macro_impact > 0:
                simulated["direction"] = "bullish"
                simulated["confidence"] = min(1.0, base_confidence + (macro_impact * 0.2))
            else:
                simulated["direction"] = "bearish"
                simulated["confidence"] = min(1.0, base_confidence + (abs(macro_impact) * 0.2))
            
            simulated["score"] = round(simulated["confidence"] * 100)
        
        simulated["meta"]["macro_factors"] = scenario_overrides["macro_factors"]
    
    simulated["meta"]["simulation_timestamp"] = str(__import__('datetime').datetime.utcnow())
    
    return simulated
