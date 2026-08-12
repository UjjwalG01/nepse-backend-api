import logging
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from app.core.database import AsyncSessionLocal
from app.services.market_service import MarketDataService

logger = logging.getLogger(__name__)


async def run_daily_sync():
    """Triggers daily metadata synchronization and market price ingestion."""
    logger.info("Executing scheduled NEPSE data sync job...")
    async with AsyncSessionLocal() as session:
        service = MarketDataService(session)
        try:
            # 1. Sync stock metadata and sector classifications
            sync_res = await service.sync_instruments()
            logger.info(f"Instrument sync complete. Records: {sync_res.get('count', 0)}")

            # 2. Sync latest market prices
            prices_res = await service.get_latest_prices()
            logger.info(
                f"Price sync complete. Source: {prices_res.get('source')}, Records: {prices_res.get('count', 0)}"
            )
        except Exception as e:
            logger.error(f"Scheduled sync job failed: {e}", exc_info=True)


def start_scheduler() -> AsyncIOScheduler:
    """Initializes and starts the AsyncIOScheduler for daily background sync tasks."""
    scheduler = AsyncIOScheduler()

    # Trigger at 19:00 NPT (13:15 UTC) daily
    scheduler.add_job(
        run_daily_sync,
        CronTrigger(hour=13, minute=15, timezone="UTC"),
        id="all_scraper_daily_sync",
        replace_existing=True,
    )

    scheduler.start()
    logger.info("Background AsyncIOScheduler started successfully.")
    return scheduler