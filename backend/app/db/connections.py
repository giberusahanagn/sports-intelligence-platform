
from __future__ import annotations

import logging
from collections.abc import Generator
from typing import Any

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings

logger = logging.getLogger(__name__)

# MongoDB is optional. PostgreSQL should work without pymongo installed.
try:
    from pymongo import MongoClient
    from pymongo.database import Database

    MONGODB_AVAILABLE = True
except ImportError:
    MongoClient = None
    Database = Any
    MONGODB_AVAILABLE = False


mongo_client: MongoClient | None = None
postgres_engine: Engine | None = None


def get_mongo_client() -> MongoClient:
    """Return the shared MongoDB client, creating it when first needed."""
    global mongo_client

    if not MONGODB_AVAILABLE:
        raise RuntimeError(
            "MongoDB support requires pymongo. "
            "Install it using: pip install pymongo"
        )

    if mongo_client is None:
        mongo_client = MongoClient(
            settings.mongodb_uri,
            serverSelectionTimeoutMS=3000,
        )

    return mongo_client


def get_mongo_database() -> Database:
    """Return the configured MongoDB database."""
    return get_mongo_client()[settings.mongodb_database]


def check_mongodb_connection() -> bool:
    """Ping MongoDB and return False when unavailable."""
    if not MONGODB_AVAILABLE:
        logger.warning("MongoDB check skipped: pymongo is not installed")
        return False

    try:
        get_mongo_client().admin.command("ping")
        return True
    except Exception:
        logger.exception("MongoDB health check failed")
        return False


def get_postgres_engine() -> Engine:
    """Return the shared SQLAlchemy PostgreSQL engine."""
    global postgres_engine

    if postgres_engine is None:
        postgres_engine = create_engine(
            settings.postgresql_url,
            pool_pre_ping=True,
        )

    return postgres_engine


SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
)


def get_db_session() -> Generator[Session, None, None]:
    """Yield a PostgreSQL session and always close it."""
    session = SessionLocal(bind=get_postgres_engine())

    try:
        yield session
    finally:
        session.close()


def check_postgresql_connection() -> bool:
    """Run a lightweight PostgreSQL health check."""
    try:
        with get_postgres_engine().connect() as connection:
            connection.exec_driver_sql("SELECT 1")

        return True
    except Exception:
        logger.exception("PostgreSQL health check failed")
        return False


def close_database_connections() -> None:
    """Close shared database resources during application shutdown."""
    global mongo_client, postgres_engine

    if mongo_client is not None:
        mongo_client.close()
        mongo_client = None

    if postgres_engine is not None:
        postgres_engine.dispose()
        postgres_engine = None
