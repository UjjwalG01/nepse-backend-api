import urllib3
import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.core.database import engine
from app.models.schema import Base
from app.api.v1.endpoints import router as api_v1_router
from app.workers.sync_worker import start_scheduler

logger = logging.getLogger(__name__)
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifecycle context manager replacing deprecated @app.on_event startup/shutdown."""
    # Startup tasks
    logger.info("Initializing database tables...")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    logger.info("Starting background sync scheduler...")
    scheduler = start_scheduler()

    yield  # Application runs while yielded

    # Shutdown tasks
    if scheduler and scheduler.running:
        logger.info("Shutting down background sync scheduler...")
        scheduler.shutdown(wait=False)


app = FastAPI(
    title=settings.PROJECT_NAME,
    lifespan=lifespan
)

# CORS Middleware for external web hosts and local dev environments
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "https://nepse-prediction.bolt.host",
        "http://localhost:5173",
        "http://localhost:3000",
        "*"
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def add_private_network_access_header(request: Request, call_next):
    """Middleware handling Chrome Private Network Access (PNA) preflight checks."""
    if request.method == "OPTIONS" and request.headers.get("Access-Control-Request-Private-Network") == "true":
        response = await call_next(request)
        response.headers["Access-Control-Allow-Private-Network"] = "true"
        return response

    response = await call_next(request)
    if request.headers.get("Access-Control-Request-Private-Network") == "true":
        response.headers["Access-Control-Allow-Private-Network"] = "true"
    return response


app.include_router(api_v1_router, prefix=settings.API_V1_STR)