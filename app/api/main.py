"""
AlphaLens NEPSE - Phase 4: API Layer
Main FastAPI Application Entry Point
"""
from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
import logging
import time
from contextlib import asynccontextmanager

from .routes import data, features, predictions, admin, simulator
from .ws_server import router as ws_router
from .metrics import setup_metrics
from .auth import api_key_auth

logger = logging.getLogger(__name__)

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup and Shutdown events"""
    logger.info("Starting AlphaLens API Service...")
    # Initialize connections (DB, Redis) here if needed globally
    yield
    logger.info("Shutting down AlphaLens API Service...")
    # Cleanup connections

app = FastAPI(
    title="AlphaLens NEPSE API",
    description="Production-grade API for NEPSE prediction engine (Phases 1-5)",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
    lifespan=lifespan
)

# Middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Configure appropriately for production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Metrics Instrumentation
setup_metrics(app)

# Exception Handlers
@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content={"error": {"code": "VALIDATION_ERROR", "message": "Invalid request parameters", "details": exc.errors()}}
    )

@app.exception_handler(Exception)
async def generic_exception_handler(request: Request, exc: Exception):
    logger.error(f"Unhandled error: {exc}", exc_info=True)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"error": {"code": "INTERNAL_ERROR", "message": "An unexpected error occurred"}}
    )

# Security Dependency (Optional for public endpoints, required for admin)
# Apply via dependencies in routers

# Include Routers
app.include_router(data.router, prefix="/api/v1", tags=["Market Data"])
app.include_router(features.router, prefix="/api/v1", tags=["Features & Patterns"])
app.include_router(predictions.router, prefix="/api/v1", tags=["Predictions"])
app.include_router(simulator.router, prefix="/api/v1", tags=["Simulation"])
app.include_router(admin.router, prefix="/api/v1", tags=["Admin & Ops"])
app.include_router(ws_router)  # WebSocket router

@app.get("/health", tags=["Health"])
async def health_check():
    return {"status": "healthy", "service": "alphalens-api"}
