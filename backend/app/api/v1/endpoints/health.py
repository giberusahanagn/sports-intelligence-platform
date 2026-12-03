import logging

from fastapi import APIRouter

from app.db.connections import check_mongodb_connection, check_postgresql_connection

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/health", tags=["health"])


@router.get("/databases")
def database_health_check() -> dict[str, object]:
    """Report connectivity for MongoDB and PostgreSQL."""
    mongo_ok = check_mongodb_connection()
    postgres_ok = check_postgresql_connection()

    return {
        "status": "ok" if mongo_ok and postgres_ok else "degraded",
        "databases": {
            "mongodb": "connected" if mongo_ok else "disconnected",
            "postgresql": "connected" if postgres_ok else "disconnected",
        },
    }

