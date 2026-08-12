import asyncio
import logging
from datetime import datetime, timedelta, timezone
from typing import Dict, Any, List, Optional

logger = logging.getLogger(__name__)

try:
    from nepse_scraper import NepseScraper
    HAS_NEPSE_SCRAPER = True
except ImportError:
    NepseScraper = None
    HAS_NEPSE_SCRAPER = False


class CircuitBreakerOpenException(Exception):
    """Raised when request attempts are blocked by active circuit breaker."""
    pass


class LiveNepseClient:
    def __init__(self, max_failures: int = 3, cooldown_minutes: int = 45):
        self.max_failures = max_failures
        self.cooldown_minutes = cooldown_minutes
        self.consecutive_failures = 0
        self.circuit_open_until: Optional[datetime] = None
        self._scraper: Optional[Any] = None

    @property
    def scraper(self):
        """Lazy-loads NepseScraper to handle missing dependencies or setup errors gracefully."""
        if not HAS_NEPSE_SCRAPER:
            raise RuntimeError("The 'nepse_scraper' package is not installed in current environment.")
        if self._scraper is None:
            self._scraper = NepseScraper(verify_ssl=False)
        return self._scraper

    def _check_circuit(self):
        """Checks whether the circuit breaker is active."""
        now = datetime.now(timezone.utc)
        if self.circuit_open_until:
            if now < self.circuit_open_until:
                raise CircuitBreakerOpenException("Circuit breaker active for LiveNepseClient.")
            else:
                # Reset breaker state after cooldown expires
                self.circuit_open_until = None
                self.consecutive_failures = 0

    def _record_failure(self):
        """Increments error counts and trips breaker when threshold is reached."""
        self.consecutive_failures += 1
        if self.consecutive_failures >= self.max_failures:
            self.circuit_open_until = datetime.now(timezone.utc) + timedelta(minutes=self.cooldown_minutes)
            logger.error(
                f"Circuit breaker tripped! LiveNepseClient disabled until {self.circuit_open_until.isoformat()}"
            )

    def _record_success(self):
        """Resets failure counter upon successful execution."""
        self.consecutive_failures = 0

    async def get_market_status(self) -> Optional[Dict[str, Any]]:
        """Checks whether the NEPSE market is currently active."""
        self._check_circuit()
        try:
            # Offloads blocking synchronous scraper execution to thread pool
            is_open = await asyncio.to_thread(self.scraper.is_market_open)
            self._record_success()
            return {"isOpen": is_open, "timestamp": datetime.now(timezone.utc).isoformat()}
        except CircuitBreakerOpenException:
            raise
        except Exception as e:
            logger.warning(f"LiveNepseClient status check failed: {e}")
            self._record_failure()
            return None

    async def get_today_prices(self) -> Optional[List[Dict[str, Any]]]:
        """Fetches current live market price bars."""
        self._check_circuit()
        try:
            # Offloads blocking synchronous scraper execution to thread pool
            prices = await asyncio.to_thread(self.scraper.get_today_price)
            self._record_success()
            return prices
        except CircuitBreakerOpenException:
            raise
        except Exception as e:
            logger.warning(f"LiveNepseClient today price fetch failed: {e}")
            self._record_failure()
            return None

    # Compatibility alias for market service methods calling get_live_prices()
    async def get_live_prices(self) -> Optional[List[Dict[str, Any]]]:
        return await self.get_today_prices()