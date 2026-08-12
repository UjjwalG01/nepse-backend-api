"""
Tests for AlphaLens Phase 3 Predictor Module

Unit tests for scoring, ensembler, risk, and backtest modules.
"""

import pytest
import pandas as pd
import numpy as np
from datetime import datetime, timedelta


class TestScoring:
    """Tests for scoring module."""
    
    def test_compute_confidence_basic(self):
        """Test confidence computation with basic inputs."""
        from app.predictor.scoring import compute_confidence
        
        signal_scores = {
            "trend": 0.7,
            "momentum": 0.6,
            "volume": 0.5,
            "patterns": 0.8,
        }
        historical_perf = {
            "trend": 0.65,
            "momentum": 0.60,
            "volume": 0.55,
            "patterns": 0.70,
        }
        volatility = 0.3
        weights = {
            "trend": 0.3,
            "momentum": 0.25,
            "volume": 0.15,
            "patterns": 0.3,
        }
        
        confidence = compute_confidence(signal_scores, historical_perf, volatility, weights)
        
        assert 0.0 <= confidence <= 1.0
        # With good scores and moderate volatility, confidence should be > 0.5
        assert confidence > 0.4
    
    def test_compute_confidence_high_volatility(self):
        """Test that high volatility reduces confidence."""
        from app.predictor.scoring import compute_confidence
        
        signal_scores = {"trend": 0.8, "momentum": 0.8}
        historical_perf = {"trend": 0.7, "momentum": 0.7}
        weights = {"trend": 0.5, "momentum": 0.5}
        
        low_vol_conf = compute_confidence(signal_scores, historical_perf, 0.1, weights)
        high_vol_conf = compute_confidence(signal_scores, historical_perf, 0.8, weights)
        
        assert high_vol_conf < low_vol_conf
    
    def test_compute_trend_score(self):
        """Test trend score computation."""
        from app.predictor.scoring import compute_trend_score
        
        # Create sample indicators DataFrame
        df = pd.DataFrame({
            "sma_20": [100, 102, 104],
            "sma_50": [98, 99, 100],
            "ema_50": [99, 100, 101],
            "ema_200": [95, 96, 97],
            "close": [103, 105, 107],
            "adx_14": [20, 25, 30],
        }, index=pd.date_range("2024-01-01", periods=3))
        
        score, evidence = compute_trend_score(df)
        
        assert 0.0 <= score <= 1.0
        assert len(evidence) > 0
    
    def test_compute_momentum_score(self):
        """Test momentum score computation."""
        from app.predictor.scoring import compute_momentum_score
        
        df = pd.DataFrame({
            "rsi_14": [45, 55, 65],
            "macd": [0.5, 1.0, 1.5],
            "macd_signal": [0.3, 0.8, 1.2],
            "stoch_k": [50, 60, 70],
            "stoch_d": [48, 58, 68],
        }, index=pd.date_range("2024-01-01", periods=3))
        
        score, evidence = compute_momentum_score(df)
        
        assert 0.0 <= score <= 1.0
    
    def test_compute_volume_score(self):
        """Test volume score computation."""
        from app.predictor.scoring import compute_volume_score
        
        df = pd.DataFrame({
            "obv": [1000, 1100, 1200],
            "cmf_20": [0.05, 0.12, 0.15],
            "volume": [10000, 12000, 15000],
            "close": [100, 102, 104],
            "open": [99, 101, 103],
        }, index=pd.date_range("2024-01-01", periods=3))
        
        score, evidence = compute_volume_score(df)
        
        assert 0.0 <= score <= 1.0
    
    def test_compute_pattern_score(self):
        """Test pattern score computation."""
        from app.predictor.scoring import compute_pattern_score
        
        patterns = [
            {"pattern_name": "BullishEngulfing", "confidence": 0.75, "end": "2024-01-10"},
            {"pattern_name": "Hammer", "confidence": 0.65, "end": "2024-01-09"},
        ]
        
        score, evidence = compute_pattern_score(patterns)
        
        assert 0.0 <= score <= 1.0
    
    def test_compute_volatility_factor(self):
        """Test volatility factor computation."""
        from app.predictor.scoring import compute_volatility_factor
        
        df = pd.DataFrame({
            "atr_14": [2.0, 2.5, 3.0],
            "close": [100, 102, 104],
            "bollinger_upper": [108, 110, 112],
            "bollinger_lower": [92, 94, 96],
        }, index=pd.date_range("2024-01-01", periods=3))
        
        vol_factor = compute_volatility_factor(df)
        
        assert 0.0 <= vol_factor <= 1.0


class TestEnsembler:
    """Tests for ensembler module."""
    
    def test_ensemble_predictions_rule_mode(self):
        """Test ensemble with rule mode."""
        from app.predictor.ensembler import ensemble_predictions
        
        rule_pred = {
            "direction": "bullish",
            "confidence": 0.75,
            "score": 75,
            "signals": {"trend": {"value": "up"}},
        }
        
        result = ensemble_predictions(rule_pred=rule_pred, mode="rule")
        
        assert result["direction"] == "bullish"
        assert result["confidence"] == 0.75
    
    def test_ensemble_predictions_hybrid_mode(self):
        """Test ensemble with hybrid mode."""
        from app.predictor.ensembler import ensemble_predictions
        
        rule_pred = {
            "direction": "bullish",
            "confidence": 0.70,
            "score": 70,
            "signals": {},
            "meta": {},
        }
        ml_pred = {
            "direction": "bearish",
            "confidence": 0.60,
            "score": 60,
            "signals": {},
            "meta": {},
        }
        
        result = ensemble_predictions(
            rule_pred=rule_pred,
            ml_pred=ml_pred,
            mode="hybrid",
            weights={"rule": 0.6, "ml": 0.4}
        )
        
        # Should be weighted average
        expected_conf = 0.6 * 0.70 + 0.4 * 0.60
        assert abs(result["confidence"] - expected_conf) < 0.01
    
    def test_ensemble_predictions_empty(self):
        """Test ensemble with no predictions."""
        from app.predictor.ensembler import ensemble_predictions
        
        result = ensemble_predictions(mode="hybrid")
        
        assert result["confidence"] == 0.0
        assert result["direction"] == "neutral"
    
    def test_apply_scenario_simulation(self):
        """Test scenario simulation application."""
        from app.predictor.ensembler import apply_scenario_simulation
        
        base_pred = {
            "symbol": "TEST",
            "direction": "bullish",
            "confidence": 0.70,
            "score": 70,
            "signals": {
                "volatility": {"atr": 2.0, "bollinger_width": 0.04},
            },
            "meta": {},
        }
        
        scenario = {"volatility_shock": 2.0}
        result = apply_scenario_simulation(base_pred, scenario)
        
        # Volatility should be doubled
        assert result["signals"]["volatility"]["atr"] == 4.0
        # Confidence should be reduced due to higher volatility
        assert result["confidence"] < 0.70


class TestRisk:
    """Tests for risk module."""
    
    def test_compute_risk_targets_basic(self):
        """Test basic risk target computation."""
        from app.predictor.risk import compute_risk_targets
        
        close = 100.0
        atr = 2.5
        
        result = compute_risk_targets(close, atr)
        
        assert "stop_loss" in result
        assert "position_size_pct" in result
        assert "targets" in result
        
        # Stop loss should be below close
        assert result["stop_loss"] < close
        
        # Targets should be above close
        assert result["targets"]["near"] > close
        assert result["targets"]["mid"] > close
        assert result["targets"]["far"] > close
    
    def test_compute_risk_targets_bearish(self):
        """Test bearish risk target computation."""
        from app.predictor.risk import compute_bearish_risk_targets
        
        close = 100.0
        atr = 2.5
        
        result = compute_bearish_risk_targets(close, atr)
        
        # For bearish, stop loss should be above close
        assert result["stop_loss"] > close
        
        # Targets should be below close
        assert result["targets"]["near"] < close
    
    def test_adjust_position_by_confidence(self):
        """Test position size adjustment by confidence."""
        from app.predictor.risk import adjust_position_by_confidence
        
        base_pos = 2.0
        
        # Low confidence should reduce position
        low_conf_pos = adjust_position_by_confidence(base_pos, 0.4)
        assert low_conf_pos < base_pos
        
        # High confidence can increase position
        high_conf_pos = adjust_position_by_confidence(base_pos, 0.8)
        assert high_conf_pos >= base_pos
        
        # Very low confidence should be zero
        very_low_pos = adjust_position_by_confidence(base_pos, 0.2)
        assert very_low_pos == 0.0
    
    def test_calculate_max_drawdown(self):
        """Test maximum drawdown calculation."""
        from app.predictor.risk import calculate_max_drawdown
        
        # Simple increasing equity curve - no drawdown
        equity1 = [100, 110, 120, 130]
        assert calculate_max_drawdown(equity1) == 0.0
        
        # Equity curve with drawdown
        equity2 = [100, 120, 100, 110]
        dd = calculate_max_drawdown(equity2)
        assert dd > 0.0
        assert abs(dd - 0.1667) < 0.01  # ~16.67% drawdown from 120 to 100


class TestBacktest:
    """Tests for backtest module."""
    
    def test_backtest_signals_basic(self):
        """Test basic backtest signal computation."""
        from app.predictor.backtest import backtest_signals
        
        # Create sample predictions
        predictions = [
            {"timestamp": "2024-01-01", "direction": "bullish", "confidence": 0.7},
            {"timestamp": "2024-01-05", "direction": "bullish", "confidence": 0.6},
            {"timestamp": "2024-01-10", "direction": "bearish", "confidence": 0.65},
        ]
        
        # Create sample price data
        dates = pd.date_range("2024-01-01", periods=20)
        price_df = pd.DataFrame({
            "open": np.linspace(100, 110, 20),
            "high": np.linspace(102, 112, 20),
            "low": np.linspace(98, 108, 20),
            "close": np.linspace(101, 111, 20),
            "volume": [10000] * 20,
        }, index=dates)
        
        result = backtest_signals("TEST", predictions, price_df, horizon_days=5)
        
        assert result["signal_count"] > 0
        assert "win_rate" in result
        assert "avg_return" in result
        assert "max_drawdown" in result
    
    def test_backtest_empty_predictions(self):
        """Test backtest with empty predictions."""
        from app.predictor.backtest import backtest_signals
        
        result = backtest_signals("TEST", [], pd.DataFrame(), horizon_days=5)
        
        assert result["signal_count"] == 0
        assert result["win_rate"] == 0.0


class TestPredictorIntegration:
    """Integration tests for predictor module."""
    
    def test_aggregate_signals_for_timestamp(self):
        """Test full signal aggregation pipeline."""
        from app.predictor.predictor import aggregate_signals_for_timestamp
        
        symbol = "TEST"
        timestamp = pd.Timestamp("2024-01-15")
        
        # Create minimal indicators DataFrame
        indicators_df = pd.DataFrame({
            "close": [100, 102, 104],
            "sma_20": [98, 100, 102],
            "rsi_14": [50, 55, 60],
            "macd": [0.5, 0.8, 1.0],
            "macd_signal": [0.3, 0.6, 0.8],
            "atr_14": [2.0, 2.2, 2.5],
            "obv": [1000, 1100, 1200],
        }, index=pd.date_range("2024-01-10", periods=3))
        
        patterns = []
        snapshot = {"last_price": 104}
        params = {}
        
        result = aggregate_signals_for_timestamp(
            symbol=symbol,
            timestamp=timestamp,
            indicators_df=indicators_df,
            patterns=patterns,
            snapshot=snapshot,
            params=params,
        )
        
        assert result["symbol"] == symbol
        assert "direction" in result
        assert "confidence" in result
        assert "signals" in result
        assert "meta" in result
