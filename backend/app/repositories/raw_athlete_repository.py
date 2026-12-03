"""MongoDB operations for unvalidated official athlete directory records."""

from datetime import datetime, timezone
import logging
from typing import Any

from pymongo import UpdateOne

from app.core.config import settings
from app.db.connections import get_mongo_database

logger = logging.getLogger(__name__)


def save_raw_athletes(records: list[dict[str, Any]]) -> int:
    """Insert or refresh source records without creating relational tables."""
    if not records:
        return 0

    collection = get_mongo_database()[settings.mongodb_raw_athletes_collection]
    now = datetime.now(timezone.utc)
    operations = [
        UpdateOne(
            {"_id": record["_id"]},
            {
                "$set": {**record, "last_seen_at": now},
                "$setOnInsert": {"first_seen_at": now},
            },
            upsert=True,
        )
        for record in records
    ]
    result = collection.bulk_write(operations, ordered=False)
    saved_count = result.upserted_count + result.modified_count
    logger.info("Saved or refreshed %s athlete records", saved_count)
    return saved_count


def get_directory_checkpoint() -> dict[str, Any] | None:
    """Get the last completed page so an interrupted crawl can resume."""
    return get_mongo_database()["ingestion_state"].find_one(
        {"_id": "athlete_directory"}
    )


def save_directory_checkpoint(
    *, page: int, total_pages: int, status: str
) -> None:
    """Save crawl progress after a directory page is stored successfully."""
    get_mongo_database()["ingestion_state"].update_one(
        {"_id": "athlete_directory"},
        {
            "$set": {
                "last_completed_page": page,
                "total_pages": total_pages,
                "status": status,
                "updated_at": datetime.now(timezone.utc),
            }
        },
        upsert=True,
    )
