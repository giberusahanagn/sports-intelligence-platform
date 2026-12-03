import logging
from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI

from app.api.v1.endpoints.health import router as health_router
from app.core.config import settings
from app.db.connections import close_database_connections

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    logger.info("Starting %s (%s)", settings.app_name, settings.app_env)
    try:
        yield
    finally:
        close_database_connections()
        logger.info("Database clients closed")


app = FastAPI(
    title=settings.app_name,
    description="Backend API for athletics data and records.",
    version="0.1.0",
    lifespan=lifespan,
)
app.include_router(health_router)


@app.get("/health", tags=["health"])
async def health_check() -> dict[str, str]:
    """Confirm that the API process is running."""
    return {"status": "ok"}
