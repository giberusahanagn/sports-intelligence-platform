import hashlib
import re

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models.coach import Coach


def normalize_name(name: str) -> str:
    return re.sub(r"\\s+", " ", (name or "").strip()).casefold()


def make_record_key(record: dict) -> str:
    profile_url = (record.get("profile_url") or "").strip()

    if profile_url:
        identity = profile_url.rstrip("/").casefold()
    else:
        identity = "|".join([
            (record.get("source_category") or "Uncategorized").strip().casefold(),
            normalize_name(record.get("name", "")),
            (record.get("source_url") or "").strip().rstrip("/").casefold(),
            str(record.get("directory_page") or ""),
        ])

    return hashlib.sha256(identity.encode("utf-8")).hexdigest()


def upsert_coaches(session: Session, records: list[dict]) -> int:
    """Insert/update coach source records by stable record_key."""
    rows = []

    for record in records:
        name = (record.get("name") or "").strip()
        if not name:
            continue

        source_categories = record.get("source_categories") or [
            record.get("source_category") or "Uncategorized"
        ]

        rows.append({
            "record_key": make_record_key(record),
            "name": name,
            "normalized_name": normalize_name(name),
            "role": record.get("role"),
            "source_category": record.get("source_category") or "Uncategorized",
            "source_categories": source_categories,
            "profile_url": record.get("profile_url"),
            "image_url": record.get("image_url"),
            "source_name": record.get("source_name"),
            "source_url": record.get("source_url"),
            "directory_page": record.get("directory_page"),
            "raw_data": record,
        })

    if not rows:
        return 0

    statement = insert(Coach).values(rows)
    statement = statement.on_conflict_do_update(
        index_elements=["record_key"],
        set_={
            "name": statement.excluded.name,
            "normalized_name": statement.excluded.normalized_name,
            "role": statement.excluded.role,
            "source_category": statement.excluded.source_category,
            "source_categories": statement.excluded.source_categories,
            "profile_url": statement.excluded.profile_url,
            "image_url": statement.excluded.image_url,
            "source_name": statement.excluded.source_name,
            "source_url": statement.excluded.source_url,
            "directory_page": statement.excluded.directory_page,
            "raw_data": statement.excluded.raw_data,
        },
    )

    session.execute(statement)
    session.commit()
    return len(rows)
