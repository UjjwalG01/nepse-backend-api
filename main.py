import logging
import urllib3
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.endpoints import router as api_v1_router
from app.core.config import settings
from app.core.database import engine
from app.models.schema import Base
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
        try:
            scheduler.shutdown(wait=False)
        except Exception as e:
            logger.warning(f"Error shutting down scheduler: {e}")

    logger.info("Closing database engine connection pool...")
    await engine.dispose()


app = FastAPI(
    title=settings.PROJECT_NAME,
    lifespan=lifespan
)

# CORS Middleware (Note: Wildcard "*" cannot be used with allow_credentials=True in browsers)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "https://nepse-prediction.bolt.host",
        "http://localhost:5173",
        "http://localhost:3000",
    ],
    allow_origin_regex=r"http://(localhost|127\.0\.0\.1)(:\d+)?",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def add_private_network_access_header(request: Request, call_next):
    """Middleware handling Chrome Private Network Access (PNA) preflight checks."""
    if request.method == "OPTIONS" and request.headers.get("Access-Control-Request-Private-Network") == "true":
        response = Response(status_code=200)
        response.headers["Access-Control-Allow-Private-Network"] = "true"
        response.headers["Access-Control-Allow-Origin"] = request.headers.get("Origin", "*")
        response.headers["Access-Control-Allow-Methods"] = "*"
        response.headers["Access-Control-Allow-Headers"] = "*"
        return response

    response = await call_next(request)
    if request.headers.get("Access-Control-Request-Private-Network") == "true":
        response.headers["Access-Control-Allow-Private-Network"] = "true"
    return response


@app.get("/health", tags=["Health"])
async def health_check():
    """Basic health check endpoint."""
    return {"status": "ok", "project": settings.PROJECT_NAME}


app.include_router(api_v1_router, prefix=settings.API_V1_STR)