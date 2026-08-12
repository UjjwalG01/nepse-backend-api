"""
Drift Detection for AlphaLens NEPSE.
Monitors data drift and concept drift in features and predictions.
"""

import numpy as np
import pandas as pd
from typing import Dict, List, Tuple, Optional
from scipy import stats


def compute_psi(expected: np.ndarray, actual: np.ndarray, buckets: int = 10) -> float:
    """
    Compute Population Stability Index (PSI) between two distributions.
    
    PSI < 0.1: No significant change
    0.1 <= PSI < 0.2: Moderate change
    PSI >= 0.2: Significant change
    """
    # Create buckets based on expected distribution
    breakpoints = np.percentile(expected, np.linspace(0, 100, buckets + 1))
    breakpoints = np.unique(breakpoints)
    
    # Calculate proportions in each bucket
    expected_counts = np.digitize(expected, breakpoints[1:-1])
    actual_counts = np.digitize(actual, breakpoints[1:-1])
    
    expected_props = np.bincount(expected_counts, minlength=buckets) / len(expected)
    actual_props = np.bincount(actual_counts, minlength=buckets) / len(actual)
    
    # Avoid division by zero
    expected_props = np.where(expected_props == 0, 0.0001, expected_props)
    actual_props = np.where(actual_props == 0, 0.0001, actual_props)
    
    # Compute PSI
    psi = np.sum((actual_props - expected_props) * np.log(actual_props / expected_props))
    return psi


def compute_kl_divergence(p: np.ndarray, q: np.ndarray) -> float:
    """Compute KL divergence between two distributions."""
    p = np.clip(p, 1e-10, 1)
    q = np.clip(q, 1e-10, 1)
    return np.sum(p * np.log(p / q))


class DriftDetector:
    """Detects data and concept drift in features and predictions."""
    
    def __init__(self, reference_data: Dict[str, np.ndarray], 
                 psi_threshold: float = 0.2,
                 ks_threshold: float = 0.05):
        self.reference_data = reference_data
        self.psi_threshold = psi_threshold
        self.ks_threshold = ks_threshold
        self.drift_reports: List[Dict] = []
    
    def check_feature_drift(self, current_data: Dict[str, np.ndarray]) -> Dict:
        """Check for drift in feature distributions."""
        drift_results = {
            "timestamp": pd.Timestamp.utcnow().isoformat(),
            "features_drifted": [],
            "feature_scores": {},
            "overall_drift": False
        }
        
        for feature_name, ref_values in self.reference_data.items():
            if feature_name not in current_data:
                continue
            
            curr_values = current_data[feature_name]
            
            # Compute PSI
            psi_score = compute_psi(ref_values, curr_values)
            
            # Compute KS test statistic
            ks_stat, ks_pvalue = stats.ks_2samp(ref_values, curr_values)
            
            drift_results["feature_scores"][feature_name] = {
                "psi": float(psi_score),
                "ks_statistic": float(ks_stat),
                "ks_pvalue": float(ks_pvalue)
            }
            
            # Check if drifted
            if psi_score > self.psi_threshold or ks_pvalue < self.ks_threshold:
                drift_results["features_drifted"].append({
                    "feature": feature_name,
                    "psi": float(psi_score),
                    "ks_pvalue": float(ks_pvalue)
                })
        
        drift_results["overall_drift"] = len(drift_results["features_drifted"]) > 0
        self.drift_reports.append(drift_results)
        
        return drift_results
    
    def check_concept_drift(self, predictions: np.ndarray, 
                           actuals: np.ndarray,
                           window_size: int = 100) -> Dict:
        """Check for concept drift using rolling performance metrics."""
        if len(predictions) < window_size * 2:
            return {"error": "Insufficient data for concept drift detection"}
        
        # Split into reference and current windows
        ref_preds = predictions[-window_size*2:-window_size]
        ref_actuals = actuals[-window_size*2:-window_size]
        curr_preds = predictions[-window_size:]
        curr_actuals = actuals[-window_size:]
        
        # Compute accuracy in both windows
        ref_accuracy = np.mean((ref_preds > 0.5) == (ref_actuals > 0.5))
        curr_accuracy = np.mean((curr_preds > 0.5) == (curr_actuals > 0.5))
        
        accuracy_drop = ref_accuracy - curr_accuracy
        
        result = {
            "timestamp": pd.Timestamp.utcnow().isoformat(),
            "reference_accuracy": float(ref_accuracy),
            "current_accuracy": float(curr_accuracy),
            "accuracy_drop": float(accuracy_drop),
            "concept_drift_detected": accuracy_drop > 0.15  # 15% drop threshold
        }
        
        return result
    
    def get_summary(self) -> Dict:
        """Get summary of recent drift reports."""
        if not self.drift_reports:
            return {"status": "no_reports"}
        
        latest = self.drift_reports[-1]
        return {
            "last_check": latest["timestamp"],
            "features_monitored": len(latest["feature_scores"]),
            "features_drifted": len(latest["features_drifted"]),
            "overall_drift": latest["overall_drift"],
            "total_checks": len(self.drift_reports)
        }


# Convenience function
def check_feature_drift(reference_period: str = '30d', 
                       comparison_period: str = '7d') -> Dict:
    """
    High-level function to check feature drift.
    In production, this would query the database for actual data.
    """
    # Placeholder - in production would fetch from DB
    # For now, return a sample report
    return {
        "status": "drift_check_complete",
        "reference_period": reference_period,
        "comparison_period": comparison_period,
        "message": "Implement DB queries to fetch actual feature data"
    }
