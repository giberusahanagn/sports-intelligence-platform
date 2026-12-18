
from __future__ import annotations

import json
import logging
import time
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

from app.ingestion.sources.indian_athletics.athlete_directory import (
    create_http_session,
)

from app.ingestion.sources.indian_athletics.athlete_postgres_directory import (
    fetch_directory_page,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s: %(message)s",
)

logger = logging.getLogger(__name__)

STATES = [
    "Andhra Pradesh",
    "Arunachal Pradesh",
    "Assam",
    "Bihar",
    "Chandigarh",
    "Chhattisgarh",
    "Delhi",
    "Goa",
    "Gujarat",
    "Haryana",
    "Himachal Pradesh",
    "Jammu and Kashmir",
    "Jharkhand",
    "Karnataka",
    "Kerala",
    "Madhya Pradesh",
    "Maharashtra",
    "Manipur",
    "Meghalaya",
    "Mizoram",
    "Nagaland",
    "Odisha",
    "Puducherry",
    "Punjab",
    "Rajasthan",
    "Sikkim",
    "Tamil Nadu",
    "Telangana",
    "Tripura",
    "Uttar Pradesh",
    "Uttarakhand",
    "West Bengal",
]

BASE_DIR = Path(__file__).resolve().parents[1]

OUTPUT_DIR = BASE_DIR / "data" / "raw" / "athlete_directory"

URLS_FILE = OUTPUT_DIR / "all_athlete_urls.json"
CHECKPOINT_FILE = OUTPUT_DIR / "collection_checkpoint.json"

REQUEST_DELAY = 1.0
MAX_RETRIES = 3


def normalize_url(url: str) -> str:
    """Normalize URL without decoding or changing its path."""
    parts = urlsplit(url.strip())

    return urlunsplit((
        parts.scheme.lower(),
        parts.netloc.lower(),
        parts.path.rstrip("/") + "/",
        "",
        "",
    ))


def load_json(path: Path, default):
    if not path.exists():
        return default

    with path.open("r", encoding="utf-8") as file:
        return json.load(file)


def save_json_atomic(path: Path, data):
    path.parent.mkdir(parents=True, exist_ok=True)

    temporary_path = path.with_suffix(path.suffix + ".tmp")

    with temporary_path.open("w", encoding="utf-8") as file:
        json.dump(data, file, indent=2, ensure_ascii=False)

    temporary_path.replace(path)


def fetch_page_with_retry(session, state, page):
    last_error = None

    for attempt in range(1, MAX_RETRIES + 1):
        try:
            return fetch_directory_page(
                session,
                state,
                page=page,
            )

        except Exception as exc:
            last_error = exc

            logger.warning(
                "Failed %s page %s, attempt %s/%s: %s",
                state,
                page,
                attempt,
                MAX_RETRIES,
                exc,
            )

            if attempt < MAX_RETRIES:
                time.sleep(attempt * 3)

    raise RuntimeError(
        f"Unable to fetch {state}, page {page}"
    ) from last_error


def main():

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    checkpoint = load_json(
        CHECKPOINT_FILE,
        {
            "completed_pages": {},
            "completed_states": [],
        },
    )

    records = load_json(
        URLS_FILE,
        {},
    )

    completed_pages = checkpoint["completed_pages"]

    session = create_http_session()

    try:

        for state_index, state in enumerate(STATES, start=1):

            logger.info(
                "\n========== STATE %s/%s: %s ==========",
                state_index,
                len(STATES),
                state,
            )

            # Page 1 establishes the current page count.
            first_page_urls, total_pages = fetch_page_with_retry(
                session,
                state,
                1,
            )

            logger.info(
                "%s: %s directory pages",
                state,
                total_pages,
            )

            if total_pages == 0:
                checkpoint["completed_states"].append(state)
                save_json_atomic(CHECKPOINT_FILE, checkpoint)
                continue

            state_completed = set(
                completed_pages.get(state, [])
            )

            for page in range(1, total_pages + 1):

                if page in state_completed:
                    continue

                if page == 1:
                    page_urls = first_page_urls
                else:
                    page_urls, _ = fetch_page_with_retry(
                        session,
                        state,
                        page,
                    )

                if not page_urls:
                    raise RuntimeError(
                        f"No URLs returned for {state}, page {page}. "
                        "Stopping to avoid marking an incomplete page."
                    )

                new_urls = 0

                for original_url in page_urls:

                    profile_url = normalize_url(original_url)

                    if profile_url not in records:
                        records[profile_url] = {
                            "profile_url": profile_url,
                            "discovered_states": [],
                        }
                        new_urls += 1

                    discovered_states = records[
                        profile_url
                    ]["discovered_states"]

                    if state not in discovered_states:
                        discovered_states.append(state)

                state_completed.add(page)

                completed_pages[state] = sorted(
                    state_completed
                )

                save_json_atomic(URLS_FILE, records)
                save_json_atomic(CHECKPOINT_FILE, checkpoint)

                logger.info(
                    "%s page %s/%s | Page URLs: %s | "
                    "New unique URLs: %s | Total unique URLs: %s",
                    state,
                    page,
                    total_pages,
                    len(page_urls),
                    new_urls,
                    len(records),
                )

                time.sleep(REQUEST_DELAY)

            if state not in checkpoint["completed_states"]:
                checkpoint["completed_states"].append(state)

            save_json_atomic(CHECKPOINT_FILE, checkpoint)

    finally:
        session.close()

    logger.info("\n========== COLLECTION COMPLETED ==========")
    logger.info("States/UTs: %s", len(STATES))
    logger.info("Unique athlete profile URLs: %s", len(records))
    logger.info("URL dataset: %s", URLS_FILE)
    logger.info("Checkpoint: %s", CHECKPOINT_FILE)


if __name__ == "__main__":
    main()
