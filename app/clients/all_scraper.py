import csv
import io
import logging
import httpx
from typing import Dict, Any, List, Optional, Union
from app.core.config import settings

logger = logging.getLogger(__name__)

DEFAULT_BASE_URLS = [
    "https://samirwagle.github.io/Nepse-All-Scraper/api",
    "https://cdn.jsdelivr.net/gh/SamirWagle/Nepse-All-Scraper@main",
    "https://raw.githubusercontent.com/SamirWagle/Nepse-All-Scraper/main",
]


class NepseAllScraperClient:
    def __init__(self):
        primary = getattr(settings, "ALL_SCRAPER_BASE_URL", None)
        cdn = getattr(settings, "ALL_SCRAPER_CDN_URL", None)

        self.urls: List[str] = []
        if primary:
            self.urls.append(str(primary).rstrip("/"))
        if cdn:
            self.urls.append(str(cdn).rstrip("/"))

        for url in DEFAULT_BASE_URLS:
            clean_url = url.rstrip("/")
            if clean_url not in self.urls:
                self.urls.append(clean_url)

        self.headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Accept": "*/*",
        }

    async def _request(
        self, 
        endpoints: Union[str, List[str]], 
        suppress_errors: bool = False
    ) -> Optional[Any]:
        """Iterates through base URLs and target file path candidates until a valid JSON response is returned."""
        endpoint_list = [endpoints] if isinstance(endpoints, str) else endpoints

        candidate_urls = []
        for base in self.urls:
            for ep in endpoint_list:
                clean_ep = ep.lstrip("/")
                candidate_urls.append(f"{base}/{clean_ep}")

        async with httpx.AsyncClient(timeout=10.0, follow_redirects=True, headers=self.headers) as client:
            for url in candidate_urls:
                try:
                    response = await client.get(url)
                    if response.status_code == 200:
                        data = response.json()
                        if data is not None:
                            logger.info(f"Successfully fetched JSON from {url}")
                            return data
                    else:
                        logger.debug(f"HTTP {response.status_code} received from {url}")
                except Exception as e:
                    logger.debug(f"Error requesting {url}: {e}")

        if not suppress_errors:
            logger.warning(f"Failed to fetch JSON for endpoints {endpoint_list} across candidate URLs.")
        return None

    async def _fetch_csv(self, relative_path: str) -> List[Dict[str, Any]]:
        """Fetches raw CSV files from CDN/repo endpoints and parses them into dictionaries."""
        clean_path = relative_path.lstrip("/")
        async with httpx.AsyncClient(timeout=12.0, follow_redirects=True, headers=self.headers) as client:
            for base in self.urls:
                url = f"{base}/{clean_path}"
                try:
                    response = await client.get(url)
                    if response.status_code == 200 and response.text.strip():
                        reader = csv.DictReader(io.StringIO(response.text))
                        records = []
                        for row in reader:
                            cleaned_row = {
                                k.strip().lower() if k else k: v.strip() if isinstance(v, str) else v
                                for k, v in row.items()
                            }
                            records.append(cleaned_row)
                        if records:
                            logger.info(f"Successfully fetched CSV with {len(records)} records from {url}")
                            return records
                except Exception as e:
                    logger.debug(f"CSV fetch error at {url}: {e}")
        return []

    async def get_status(self) -> Dict[str, Any]:
        """Fetches status details or probes health via price endpoints if status.json is unpopulated."""
        data = await self._request(["status.json", "api/status.json", "data/status.json"])
        if isinstance(data, dict) and data:
            return data

        latest_data = await self.get_latest_prices()
        if latest_data:
            return {
                "status": "ONLINE",
                "all_scraper_online": True,
                "source": "fallback_probe_latest"
            }

        return {}

    async def get_companies(self) -> List[Dict[str, Any]]:
        """Fetches list of active companies."""
        data = await self._request([
            "companies.json",
            "api/companies.json",
            "data/companies.json",
            "company_list.json",
            "data/company_list.json"
        ])
        if isinstance(data, list):
            return data
        elif isinstance(data, dict):
            return data.get("companies") or data.get("data") or []
        return []

    async def get_latest_prices(self) -> Union[Dict[str, Any], List[Dict[str, Any]]]:
        """Fetches latest price snapshot for all symbols."""
        data = await self._request([
            "latest.json",
            "api/latest.json",
            "todays_price.json",
            "data/latest.json"
        ])
        return data if data is not None else {}

    async def fetch_todays_price(self) -> Union[Dict[str, Any], List[Dict[str, Any]]]:
        """Alias for compatibility with market services."""
        return await self.get_latest_prices()

    async def get_price_history(self, symbol: str) -> List[Dict[str, Any]]:
        """Fetches historical OHLC price bars for a symbol from JSON or repository CSV."""
        formatted_symbol = symbol.replace("/", "-").upper()

        # 1. Attempt JSON endpoints silently (suppresses candidate 404 log warnings)
        data = await self._request(
            [
                f"prices/{formatted_symbol}.json",
                f"api/prices/{formatted_symbol}.json",
                f"data/prices/{formatted_symbol}.json",
            ],
            suppress_errors=True,
        )

        if isinstance(data, list) and data:
            return data
        elif isinstance(data, dict):
            extracted = data.get("data") or data.get("prices")
            if isinstance(extracted, list) and extracted:
                return extracted

        # 2. Fallback to repository company-wise CSV (data/company-wise/{SYMBOL}/prices.csv)
        csv_rows = await self._fetch_csv(f"data/company-wise/{formatted_symbol}/prices.csv")
        history = []

        def _safe_float(val: Any, fallback: float = 0.0) -> float:
            if val is None or val == "":
                return fallback
            try:
                # Remove commas from formatted numeric strings like "1,250.00"
                clean_str = str(val).replace(",", "").strip()
                parsed = float(clean_str)
                return parsed if parsed > 0 else fallback
            except (ValueError, TypeError):
                return fallback

        for row in csv_rows:
            if not isinstance(row, dict):
                continue

            date_val = row.get("date") or row.get("published_date") or row.get("ts")
            if not date_val:
                continue

            close_val = _safe_float(row.get("ltp") or row.get("close") or row.get("close_price"))
            if close_val <= 0:
                continue

            open_val = _safe_float(row.get("open") or row.get("open_price"), fallback=close_val)
            high_val = _safe_float(row.get("high") or row.get("high_price"), fallback=close_val)
            low_val = _safe_float(row.get("low") or row.get("low_price"), fallback=close_val)
            volume_val = _safe_float(row.get("qty") or row.get("volume") or row.get("total_traded_quantity"))
            turnover_val = _safe_float(row.get("turnover"))

            history.append({
                "date": str(date_val).strip(),
                "open": open_val,
                "high": high_val,
                "low": low_val,
                "close": close_val,
                "percent_change": row.get("percent_change") or row.get("point_change"),
                "volume": volume_val,
                "turnover": turnover_val,
            })

        return history

    async def get_dividends(self, symbol: str) -> List[Dict[str, Any]]:
        """Fetches dividend history for a symbol with JSON and repository CSV fallback."""
        formatted_symbol = symbol.replace("/", "-").upper()

        # 1. Attempt JSON endpoints
        data = await self._request([
            f"dividends/{formatted_symbol}.json",
            f"api/dividends/{formatted_symbol}.json",
            f"data/dividends/{formatted_symbol}.json",
        ])
        if isinstance(data, list) and data:
            return data
        elif isinstance(data, dict):
            extracted = data.get("data") or data.get("dividends")
            if isinstance(extracted, list) and extracted:
                return extracted

        # 2. Fallback to repository company-wise CSV
        csv_rows = await self._fetch_csv(f"data/company-wise/{formatted_symbol}/dividend.csv")
        dividends = []
        for row in csv_rows:
            if not isinstance(row, dict):
                continue
            # Map standard Nepse-All-Scraper dividend CSV headers
            fiscal_year = row.get("fiscal_year") or row.get("fy") or row.get("year")
            bonus = row.get("bonus_dividend") or row.get("bonus") or row.get("bonus_share") or 0.0
            cash = row.get("cash_dividend") or row.get("cash") or 0.0

            if fiscal_year or bonus or cash:
                dividends.append({
                    "fiscal_year": fiscal_year,
                    "bonus_dividend": float(bonus) if str(bonus).replace('.', '', 1).isdigit() else bonus,
                    "cash_dividend": float(cash) if str(cash).replace('.', '', 1).isdigit() else cash,
                    "book_closure_date": row.get("book_closure_date") or row.get("bookclosure_date"),
                })
        return dividends

    async def get_right_shares(self, symbol: str) -> List[Dict[str, Any]]:
        """Fetches right share history for a symbol with JSON and repository CSV fallback."""
        formatted_symbol = symbol.replace("/", "-").upper()

        # 1. Attempt JSON endpoints
        data = await self._request([
            f"right-shares/{formatted_symbol}.json",
            f"api/right-shares/{formatted_symbol}.json",
            f"data/right-shares/{formatted_symbol}.json",
        ])
        if isinstance(data, list) and data:
            return data
        elif isinstance(data, dict):
            extracted = data.get("data") or data.get("right_shares")
            if isinstance(extracted, list) and extracted:
                return extracted

        # 2. Fallback to repository company-wise CSV
        csv_rows = await self._fetch_csv(f"data/company-wise/{formatted_symbol}/right-share.csv")
        right_shares = []
        for row in csv_rows:
            if not isinstance(row, dict):
                continue
            # Map standard Nepse-All-Scraper right share CSV headers
            ratio = row.get("ratio") or row.get("right_ratio")
            units = row.get("units") or row.get("quantity") or row.get("shares")

            if ratio or units:
                right_shares.append({
                    "fiscal_year": row.get("fiscal_year") or row.get("fy"),
                    "ratio": ratio,
                    "units": units,
                    "book_closure_date": row.get("book_closure_date") or row.get("bookclosure_date"),
                })
        return right_shares


# Alias for backward compatibility
AllScraperClient = NepseAllScraperClient