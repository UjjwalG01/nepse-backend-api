import logging
from datetime import datetime, timezone
from typing import Dict, Any, List, Optional, Union
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy import delete

from app.models.schema import Instrument, PriceBar, IngestionRun
from app.clients.all_scraper import AllScraperClient

try:
    from app.clients.live_nepse import LiveNepseClient
except ImportError:
    LiveNepseClient = None

logger = logging.getLogger(__name__)


class MarketDataService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.all_scraper = AllScraperClient()
        self.live_scraper = LiveNepseClient() if LiveNepseClient else None

    def _normalize_records(self, raw_data: Any) -> List[Dict[str, Any]]:
        """Unwraps heterogeneous list/dict responses into a standardized list of record dicts."""
        if not raw_data:
            return []

        if isinstance(raw_data, list):
            return [item for item in raw_data if isinstance(item, dict)]

        if isinstance(raw_data, dict):
            unwrapped = (
                raw_data.get("data")
                or raw_data.get("prices")
                or raw_data.get("companies")
                or raw_data.get("result")
                or raw_data.get("items")
            )
            if isinstance(unwrapped, list):
                return [item for item in unwrapped if isinstance(item, dict)]
            elif isinstance(unwrapped, dict):
                records = []
                for k, v in unwrapped.items():
                    if isinstance(v, dict):
                        item = dict(v)
                        item.setdefault("symbol", k)
                        records.append(item)
                return records

            records = []
            for k, v in raw_data.items():
                if isinstance(v, dict):
                    item = dict(v)
                    item.setdefault("symbol", k)
                    records.append(item)
                elif isinstance(v, str):
                    records.append({"symbol": k, "name": k, "sector": v})
            return records

        return []

    async def get_latest_prices(self) -> Dict[str, Any]:
        """Fetches latest quotes from local DB or falls back sequentially to All-Scraper and Live-Scraper."""
        stmt = select(PriceBar).order_by(PriceBar.ts.desc()).limit(100)
        result = await self.db.execute(stmt)
        existing_bars = result.scalars().all()

        if existing_bars:
            return {
                "source": "database",
                "count": len(existing_bars),
                "data": [
                    {
                        "symbol": bar.symbol,
                        "open": bar.open,
                        "high": bar.high,
                        "low": bar.low,
                        "close": bar.close,
                        "volume": bar.volume,
                        "timestamp": bar.ts.isoformat() if bar.ts else None,
                    }
                    for bar in existing_bars
                ],
            }

        # Fallback 1: Nepse-All-Scraper
        try:
            raw_data = await self.all_scraper.get_latest_prices()
            records = self._normalize_records(raw_data)
            if records:
                saved_bars = await self._persist_live_bars(records, source="all_scraper")
                if saved_bars:
                    return {"source": "all_scraper", "count": len(saved_bars), "data": saved_bars}
        except Exception as e:
            logger.warning(f"All-Scraper failed, attempting Live Scraper fallback: {e}")

        # Fallback 2: Live NEPSE Scraper
        if self.live_scraper:
            try:
                raw_data = await self.live_scraper.get_live_prices()
                records = self._normalize_records(raw_data)
                if records:
                    saved_bars = await self._persist_live_bars(records, source="live_scraper")
                    return {"source": "live_scraper", "count": len(saved_bars), "data": saved_bars}
            except Exception as e:
                logger.error(f"Live Scraper failed: {e}")

        return {"source": "none", "count": 0, "data": []}

    async def reset_and_resync_prices(self) -> Dict[str, Any]:
        """Clears all existing price bars from PostgreSQL and re-fetches fresh market prices."""
        try:
            # 1. Delete all existing PriceBar records
            stmt = delete(PriceBar)
            result = await self.db.execute(stmt)
            deleted_count = result.rowcount
            await self.db.commit()
            logger.info(f"Cleared {deleted_count} PriceBar records from database.")

            # 2. Fetch fresh prices directly from scrapers (bypassing DB read)
            # We explicitly query all_scraper first to get fresh records
            raw_data = await self.all_scraper.get_latest_prices()
            records = self._normalize_records(raw_data)
            
            source = "all_scraper"
            if not records and self.live_scraper:
                raw_data = await self.live_scraper.get_live_prices()
                records = self._normalize_records(raw_data)
                source = "live_scraper"

            if not records:
                return {
                    "success": False,
                    "deleted_count": deleted_count,
                    "inserted_count": 0,
                    "message": "Cleared DB, but scraper sources returned no new records.",
                }

            # 3. Persist new records into DB
            saved_bars = await self._persist_live_bars(records, source=source)
            
            return {
                "success": True,
                "deleted_count": deleted_count,
                "inserted_count": len(saved_bars),
                "source": source,
                "data": saved_bars,
            }

        except Exception as e:
            await self.db.rollback()
            logger.error(f"Error resetting price database: {e}", exc_info=True)
            return {"success": False, "error": str(e)}

    async def _persist_live_bars(self, records: Union[List[Dict[str, Any]], Dict[str, Any]], source: str) -> List[Dict[str, Any]]:
        """Persists incoming raw stock price dicts into Instruments & PriceBars tables."""
        normalized_records = self._normalize_records(records) if not isinstance(records, list) else records
        saved_data = []
        now = datetime.now(timezone.utc)

        def _extract_float(item: Dict[str, Any], keys: List[str], fallback: float = 0.0) -> float:
            for k in keys:
                val = item.get(k)
                if val is not None and val != "":
                    try:
                        f_val = float(val)
                        if f_val > 0:
                            return f_val
                    except (ValueError, TypeError):
                        continue
            return fallback

        stmt = select(Instrument)
        result = await self.db.execute(stmt)
        existing_map = {inst.symbol: inst for inst in result.scalars().all()}

        for item in normalized_records:
            if not isinstance(item, dict):
                continue

            raw_symbol = item.get("symbol") or item.get("stockSymbol") or item.get("ticker")
            if not raw_symbol:
                continue

            symbol = str(raw_symbol).strip().upper()
            company_name = item.get("companyName") or item.get("securityName") or item.get("name") or symbol

            if symbol not in existing_map:
                sector = item.get("sector") or self._infer_nepse_sector(company_name, symbol)
                inst = Instrument(
                    symbol=symbol,
                    name=company_name,
                    sector=sector,
                    is_active=True,
                    updated_at=now,
                )
                self.db.add(inst)
                existing_map[symbol] = inst

            close_price = _extract_float(item, ["lastTradedPrice", "ltp", "close", "closePrice", "previousClose"])
            open_price = _extract_float(item, ["openPrice", "open"], fallback=close_price)
            high_price = _extract_float(item, ["highPrice", "high"], fallback=close_price)
            low_price = _extract_float(item, ["lowPrice", "low"], fallback=close_price)
            volume = _extract_float(item, ["totalTradedQuantity", "totalTradeQuantity", "tradedQuantity", "volume"])

            price_bar = PriceBar(
                symbol=symbol,
                ts=now,
                open=open_price,
                high=high_price,
                low=low_price,
                close=close_price,
                volume=volume,
                source=source,
            )
            self.db.add(price_bar)

            saved_data.append(
                {
                    "symbol": symbol,
                    "open": open_price,
                    "high": high_price,
                    "low": low_price,
                    "close": close_price,
                    "volume": volume,
                    "timestamp": now.isoformat(),
                }
            )

        run_log = IngestionRun(
            source_name=source,
            status="SUCCESS",
            started_at=now,
            finished_at=now,
            records_processed=len(saved_data),
        )
        self.db.add(run_log)

        await self.db.commit()
        return saved_data

    def _infer_nepse_sector(self, name: str, symbol: str) -> str:
        """Fallback NEPSE sector classifier based on company naming standards."""
        name_upper = (name or "").upper()
        sym_upper = (symbol or "").upper()

        if "DEBENTURE" in name_upper or "BOND" in name_upper or "%" in name_upper or "D8" in sym_upper or "D7" in sym_upper or "D89" in sym_upper:
            return "Debenture & Bond"
        if "MUTUAL FUND" in name_upper or "YOJANA" in name_upper or "FUND" in name_upper or "SCHEME" in name_upper or "MUTUAL" in name_upper:
            return "Mutual Fund"
        if "LAGHUBITTA" in name_upper or "MICROFINANCE" in name_upper or "BITTIYA" in name_upper or "BSL" in sym_upper or "LBS" in sym_upper:
            return "Microfinance"
        if "HYDRO" in name_upper or "JALVIDHYUT" in name_upper or "POWER" in name_upper or "URJA" in name_upper or "ENERGY" in name_upper or "JAL" in name_upper:
            return "Hydro Power"
        if "LIFE INSURANCE" in name_upper or "LIFE" in name_upper:
            return "Life Insurance"
        if "INSURANCE" in name_upper or "REINSURANCE" in name_upper:
            return "Non Life Insurance"
        if "BIKAS BANK" in name_upper or "DEVELOPMENT BANK" in name_upper or "BBL" in sym_upper:
            return "Development Bank"
        if "BANK" in name_upper or "BANKING" in name_upper:
            return "Commercial Banks"
        if "FINANCE" in name_upper or "FINANCIAL" in name_upper or "CFCL" in sym_upper:
            return "Finance"
        if "HOTEL" in name_upper or "RESORT" in name_upper or "TOURISM" in name_upper or "CABLECAR" in name_upper:
            return "Hotels & Tourism"
        if "INVESTMENT" in name_upper or "CIT" in sym_upper or "NIFRA" in sym_upper or "TRUST" in name_upper:
            return "Investment"
        if "CEMENT" in name_upper or "DISTILLERY" in name_upper or "BOTTLERS" in name_upper or "MANUFACTURING" in name_upper or "PHARMA" in name_upper or "COLOUR" in name_upper:
            return "Manufacturing & Processing"
        if "TRADING" in name_upper or "STC" in sym_upper or "STORE" in name_upper or "BAZAR" in name_upper:
            return "Trading"

        return "Others"

    async def sync_instruments(self) -> Dict[str, Any]:
        """Fetches company metadata, resolves sectors, and updates existing instruments in PostgreSQL."""
        try:
            raw_companies = await self.all_scraper.get_companies()
            companies_list = self._normalize_records(raw_companies)

            stmt = select(Instrument)
            result = await self.db.execute(stmt)
            existing_map = {inst.symbol: inst for inst in result.scalars().all()}

            synced_count = 0
            now = datetime.now(timezone.utc)

            for item in companies_list:
                if not isinstance(item, dict):
                    continue

                raw_symbol = item.get("symbol") or item.get("stockSymbol") or item.get("ticker")
                if not raw_symbol:
                    continue

                symbol = str(raw_symbol).strip().upper()
                name = (
                    item.get("name")
                    or item.get("companyName")
                    or item.get("securityName")
                    or symbol
                )

                raw_sector = (
                    item.get("sector")
                    or item.get("sectorName")
                    or item.get("sector_name")
                    or item.get("group")
                    or item.get("groupName")
                )
                if isinstance(raw_sector, dict):
                    raw_sector = raw_sector.get("sectorName") or raw_sector.get("name")

                if raw_sector and str(raw_sector).strip() and str(raw_sector).strip().lower() != "unknown":
                    sector = str(raw_sector).strip()
                else:
                    sector = self._infer_nepse_sector(name, symbol)

                if symbol in existing_map:
                    inst = existing_map[symbol]
                    inst.name = name
                    inst.sector = sector
                    inst.updated_at = now
                else:
                    inst = Instrument(
                        symbol=symbol,
                        name=name,
                        sector=sector,
                        is_active=True,
                        updated_at=now,
                    )
                    self.db.add(inst)
                    existing_map[symbol] = inst

                synced_count += 1

            for inst in existing_map.values():
                if not inst.sector or inst.sector.lower() == "unknown":
                    inst.sector = self._infer_nepse_sector(inst.name, inst.symbol)
                    inst.updated_at = now
                    synced_count += 1

            run_log = IngestionRun(
                source_name="all_scraper_metadata",
                status="SUCCESS",
                started_at=now,
                finished_at=datetime.now(timezone.utc),
                records_processed=synced_count,
            )
            self.db.add(run_log)

            await self.db.commit()
            return {"success": True, "count": synced_count}

        except Exception as e:
            await self.db.rollback()
            logger.error(f"Error in sync_instruments: {e}", exc_info=True)
            return {"success": False, "count": 0, "error": str(e)}