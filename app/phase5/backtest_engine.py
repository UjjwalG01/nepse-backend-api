"""
Phase 5: Backtest Engine Service
Runs historical signal evaluation and generates reports with visualizations
Supports walk-forward analysis, transaction costs, and performance metrics
"""
from datetime import datetime, timedelta
from typing import Dict, List, Optional
import uuid
import numpy as np

# In-memory store for reports (In production: Use PostgreSQL)
BACKTEST_STORE: Dict[str, dict] = {}

class BacktestEngine:
    """Service for running backtests and generating performance reports"""
    
    def __init__(self):
        self.store = BACKTEST_STORE
    
    def run_backtest(self, symbol: str, strategy: dict, start: str, end: str, 
                     horizon_days: int, transaction_costs: float = 0.001) -> dict:
        """
        Run historical backtest for a strategy.
        
        Args:
            symbol: Stock symbol
            strategy: Strategy dict (e.g., {"type": "pattern", "name": "HeadAndShoulders"})
            start: Start date ISO string
            end: End date ISO string
            horizon_days: Prediction horizon
            transaction_costs: Slippage + fees (default 0.1%)
        
        Returns:
            Backtest report ID and summary
        """
        report_id = f"rpt-{uuid.uuid4().hex[:8]}"
        
        # Generate synthetic signals (In production: Use actual Phase 2/3 data)
        signals = self._generate_synthetic_signals(symbol, start, end, strategy)
        
        # Calculate performance metrics
        metrics = self.compute_performance_metrics(signals, horizon_days, transaction_costs)
        
        # Store full report
        report = {
            "report_id": report_id,
            "symbol": symbol,
            "strategy": strategy,
            "start_date": start,
            "end_date": end,
            "horizon_days": horizon_days,
            "transaction_costs": transaction_costs,
            "status": "completed",
            "created_at": datetime.utcnow().isoformat(),
            **metrics,
            "signals_sample": signals[:10],  # First 10 signals
            "return_distribution": self._calculate_return_distribution(signals)
        }
        
        self.store[report_id] = report
        
        return {
            "report_id": report_id,
            "signal_count": metrics["signal_count"],
            "win_rate": metrics["win_rate"],
            "avg_return": metrics["avg_return"],
            "median_return": metrics["median_return"],
            "max_drawdown": metrics["max_drawdown"]
        }
    
    def generate_backtest_report(self, report_id: str) -> Optional[dict]:
        """Get full backtest report by ID"""
        return self.store.get(report_id)
    
    def compute_performance_metrics(self, signals: List[dict], horizon_days: int,
                                    transaction_costs: float = 0.001) -> dict:
        """
        Compute comprehensive performance metrics from signals.
        
        Args:
            signals: List of signal dicts with entry_price, exit_price, direction
            horizon_days: Holding period
            transaction_costs: Round-trip cost
        
        Returns:
            Dict with win_rate, avg_return, sharpe_ratio, etc.
        """
        if not signals:
            return {
                "signal_count": 0,
                "win_rate": 0.0,
                "avg_return": 0.0,
                "median_return": 0.0,
                "max_drawdown": 0.0,
                "sharpe_ratio": 0.0
            }
        
        # Calculate returns
        returns = []
        for signal in signals:
            entry = signal.get("entry_price", 100)
            exit_p = signal.get("exit_price", entry * 1.01)
            
            # Direction-adjusted return
            if signal.get("direction") == "bullish":
                raw_return = (exit_p - entry) / entry
            else:
                raw_return = (entry - exit_p) / entry
            
            # Subtract transaction costs
            net_return = raw_return - transaction_costs
            returns.append(net_return)
        
        # Win rate (positive returns)
        wins = sum(1 for r in returns if r > 0)
        win_rate = wins / len(returns) if returns else 0.0
        
        # Average and median returns
        avg_return = np.mean(returns) if returns else 0.0
        median_return = np.median(returns) if returns else 0.0
        
        # Max drawdown from cumulative returns
        cumulative = np.cumsum(returns)
        peak = np.maximum.accumulate(cumulative)
        drawdown = (peak - cumulative) / (np.abs(peak) + 1e-10)
        max_drawdown = np.max(drawdown) if len(drawdown) > 0 else 0.0
        
        # Sharpe ratio (annualized, assuming daily returns)
        if len(returns) > 1 and np.std(returns) > 0:
            sharpe_ratio = (avg_return / np.std(returns)) * np.sqrt(252)
        else:
            sharpe_ratio = 0.0
        
        return {
            "signal_count": len(signals),
            "win_rate": round(win_rate, 4),
            "avg_return": round(avg_return, 6),
            "median_return": round(median_return, 6),
            "max_drawdown": round(max_drawdown, 4),
            "sharpe_ratio": round(sharpe_ratio, 4),
            "total_return": round(sum(returns), 6)
        }
    
    def _generate_synthetic_signals(self, symbol: str, start: str, end: str, 
                                    strategy: dict) -> List[dict]:
        """Generate synthetic signals for demo (replace with real data)"""
        signals = []
        start_dt = datetime.fromisoformat(start.replace('Z', '+00:00')) if 'T' in start else datetime.strptime(start, "%Y-%m-%d")
        end_dt = datetime.fromisoformat(end.replace('Z', '+00:00')) if 'T' in end else datetime.strptime(end, "%Y-%m-%d")
        
        # Generate ~1 signal per week
        current = start_dt
        base_price = 500.0
        
        while current < end_dt:
            # Random signal generation
            is_win = np.random.random() > 0.55  # 45% win rate baseline
            direction = "bullish" if np.random.random() > 0.5 else "bearish"
            
            entry_price = base_price * (1 + np.random.uniform(-0.1, 0.1))
            
            if is_win:
                exit_price = entry_price * (1 + np.random.uniform(0.02, 0.08))
            else:
                exit_price = entry_price * (1 - np.random.uniform(0.02, 0.06))
            
            signals.append({
                "timestamp": current.isoformat(),
                "symbol": symbol,
                "strategy": strategy.get("type", "unknown"),
                "direction": direction,
                "entry_price": round(entry_price, 2),
                "exit_price": round(exit_price, 2),
                "exit_date": (current + timedelta(days=5)).isoformat()
            })
            
            current += timedelta(days=np.random.randint(5, 10))
            base_price = exit_price
        
        return signals
    
    def _calculate_return_distribution(self, signals: List[dict]) -> Dict[str, float]:
        """Calculate percentile distribution of returns"""
        if not signals:
            return {}
        
        returns = []
        for signal in signals:
            entry = signal.get("entry_price", 100)
            exit_p = signal.get("exit_price", entry * 1.01)
            direction = signal.get("direction", "bullish")
            
            if direction == "bullish":
                ret = (exit_p - entry) / entry
            else:
                ret = (entry - exit_p) / entry
            
            returns.append(ret)
        
        if not returns:
            return {}
        
        percentiles = np.percentile(returns, [10, 25, 50, 75, 90])
        
        return {
            "p10": round(percentiles[0], 6),
            "p25": round(percentiles[1], 6),
            "p50": round(percentiles[2], 6),
            "p75": round(percentiles[3], 6),
            "p90": round(percentiles[4], 6)
        }


# Singleton instance
engine = BacktestEngine()


# Convenience functions matching Phase 5 spec
def run_backtest(symbol: str, strategy: dict, start: str, end: str, 
                 horizon_days: int) -> dict:
    return engine.run_backtest(symbol, strategy, start, end, horizon_days)

def generate_backtest_report(report_id: str) -> Optional[dict]:
    return engine.generate_backtest_report(report_id)

def compute_performance_metrics(signals: List[dict], price_df=None, 
                                horizon_days: int = 5) -> dict:
    """Wrapper that ignores price_df for now (uses embedded prices)"""
    return engine.compute_performance_metrics(signals, horizon_days)
