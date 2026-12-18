from __future__ import annotations
from sqlalchemy import text

import asyncio
import json
import logging
import os
import re
import time

from pathlib import Path
from typing import Any
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

from crawl4ai import (
    AsyncWebCrawler,
    BrowserConfig,
    CrawlerRunConfig,
    CacheMode,
)

from app.db.connections import get_postgres_engine, SessionLocal

from app.ingestion.sources.indian_athletics.athlete_directory import (
    create_http_session,
)

from app.ingestion.sources.indian_athletics.athlete_profile import (
    extract_athlete_profile,
)

from app.repositories.athlete_repository import (
    upsert_athlete_bundle,
)

from app.validators.athlete_validator import (
    validate_athlete,
)


# ============================================================
# CONFIGURATION
# ============================================================

logger = logging.getLogger(__name__)

DIRECTORY_URL = "https://indianathletics.in/athlete-profiles/"

BACKEND_DIR = Path(__file__).resolve().parents[4]

CHECKPOINT_DIR = BACKEND_DIR / "data" / "checkpoints"

MAX_RETRIES = 3


# ============================================================
# CHECKPOINT MANAGEMENT
# ============================================================

def safe_key(value: str) -> str:
    return re.sub(
        r"[^a-zA-Z0-9_-]+",
        "_",
        value.strip().lower(),
    ).strip("_") or "unknown"


def checkpoint_path(state_value: str) -> Path:

    CHECKPOINT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    return CHECKPOINT_DIR / (
        f"afi_athletes_state_{safe_key(state_value)}.json"
    )


def load_checkpoint(state_value: str) -> dict[str, Any]:

    path = checkpoint_path(state_value)

    if not path.exists():

        return {
            "state_value": state_value,
            "next_page": 1,
            "completed_pages": [],
            "failed_urls": [],
            "updated_at": None,
        }

    with path.open(
        "r",
        encoding="utf-8",
    ) as file:

        data = json.load(file)

    if data.get("state_value") != state_value:
        raise ValueError(
            f"Checkpoint state mismatch: {path}"
        )

    data.setdefault("next_page", 1)
    data.setdefault("completed_pages", [])
    data.setdefault("failed_urls", [])

    return data


def save_checkpoint(
    state_value: str,
    data: dict[str, Any],
) -> None:

    path = checkpoint_path(state_value)

    temp_path = path.with_suffix(".tmp")

    data["updated_at"] = time.strftime(
        "%Y-%m-%dT%H:%M:%S"
    )

    with temp_path.open(
        "w",
        encoding="utf-8",
    ) as file:

        json.dump(
            data,
            file,
            indent=4,
            ensure_ascii=False,
        )

    os.replace(temp_path, path)


# ============================================================
# DISCOVER AFI STATES
# ============================================================

def discover_states(session) -> list[tuple[str, str]]:

    response = session.get(
        DIRECTORY_URL,
        headers={
            "User-Agent": "Mozilla/5.0",
        },
        timeout=(15, 60),
    )

    response.raise_for_status()

    soup = BeautifulSoup(
        response.text,
        "html.parser",
    )

    select = soup.select_one(
        'select[name="astate"]'
    )

    if select is None:

        raise RuntimeError(
            "AFI state selector was not found. "
            "Stopping before ingestion."
        )

    states = []
    seen = set()

    for option in select.select("option"):

        value = (
            option.get("value") or ""
        ).strip()

        label = option.get_text(
            " ",
            strip=True,
        )

        if not value:
            continue

        if label.lower() in {
            "all",
            "all states",
            "select state",
            "choose state",
        }:
            continue

        if value in seen:
            continue

        seen.add(value)

        states.append(
            (value, label or value)
        )

    if not states:

        raise RuntimeError(
            "No usable AFI state filter values found."
        )

    logger.info(
        "DISCOVERED %s AFI STATE/UT VALUES",
        len(states),
    )

    for value, label in states:

        logger.info(
            "STATE FILTER | %s | value=%s",
            label,
            value,
        )

    return states


# ============================================================
# FETCH STATE-WISE DIRECTORY PAGE
# ============================================================

def fetch_directory_page(
    session,
    state_value: str,
    state_label: str,
    page: int,
) -> tuple[list[str], int]:

    params = {
        "astate": state_value,
    }

    if page > 1:

        params["apage"] = str(page)

    response = session.get(
        DIRECTORY_URL,
        params=params,
        headers={
            "User-Agent": "Mozilla/5.0",
            "X-Requested-With": "fetch",
        },
        timeout=(15, 60),
    )

    response.raise_for_status()

    soup = BeautifulSoup(
        response.text,
        "html.parser",
    )

    count = soup.select_one(
        "[data-afi-count]"
    )

    results = soup.select_one(
        "[data-afi-results]"
    )

    count_text = (
        count.get_text(" ", strip=True)
        if count else ""
    )

    match = re.search(
        r"page\s+([\d,]+)\s+of\s+([\d,]+)",
        count_text,
        re.IGNORECASE,
    )

    if not results or not match:

        hint = (
            results.get_text(" ", strip=True)[:250]
            if results else "Results container missing"
        )

        raise RuntimeError(
            f"Invalid AFI response for {state_label}, "
            f"page {page}. Count={count_text!r}; "
            f"Results={hint!r}"
        )

    current_page = int(
        match.group(1).replace(",", "")
    )

    total_pages = int(
        match.group(2).replace(",", "")
    )

    if current_page != page:

        raise RuntimeError(
            f"Pagination mismatch: requested {page}, "
            f"AFI returned {current_page}/{total_pages}"
        )

    urls = []
    seen = set()

    for link in results.select(
        'a[href*="/athlete/"]'
    ):

        href = link.get("href")

        if not href:
            continue

        absolute = urljoin(
            response.url,
            href,
        )

        parsed = urlparse(absolute)

        if parsed.hostname not in {
            "indianathletics.in",
            "www.indianathletics.in",
        }:
            continue

        canonical = (
            parsed._replace(
                query="",
                fragment="",
            ).geturl().rstrip("/")
            + "/"
        )

        if canonical not in seen:

            seen.add(canonical)
            urls.append(canonical)

    logger.info(
        "DIRECTORY | %s | PAGE %s/%s | %s PROFILES",
        state_label,
        page,
        total_pages,
        len(urls),
    )

    return urls, total_pages


#==============================================================

def backfill_missing_locations() -> dict[str, int]:
    """
    Backfill missing athlete locations using AFI state-filtered
    directory results.

    Existing non-empty locations are never overwritten.
    No athlete profile crawling is performed.
    """

    engine = get_postgres_engine()
    http = create_http_session()

    summary = {
        "states_processed": 0,
        "pages_processed": 0,
        "locations_updated": 0,
        "failed_pages": 0,
    }

    update_sql = text("""
        UPDATE athletes
        SET location = :location
        WHERE profile_url = :profile_url
          AND (
              location IS NULL
              OR TRIM(location) = ''
          )
    """)

    try:
        states = discover_states(http)

        logger.info(
            "LOCATION BACKFILL | Discovered %s states",
            len(states),
        )

        with SessionLocal(bind=engine) as db:

            for state_value, state_label in states:

                logger.info(
                    "LOCATION BACKFILL | STATE: %s",
                    state_label,
                )

                try:
                    page = 1

                    while True:

                        try:
                            urls, total_pages = fetch_directory_page(
                                http,
                                state_value,
                                state_label,
                                page,
                            )

                        except RuntimeError as exc:
                            if "No athletes found" in str(exc):
                                logger.info(
                                    "STATE COMPLETE | %s | Reached final page %s",
                                    state_label,
                                    page,
                                )
                                break

                            raise

                        if page > total_pages:
                            break

                        if not urls:
                            logger.warning(
                                "No URLs for %s page %s",
                                state_label,
                                page,
                            )
                            break

                        updates = [
                            {
                                "location": state_label,
                                "profile_url": url,
                            }
                            for url in urls
                        ]

                        result = db.execute(
                            update_sql,
                            updates,
                        )

                        db.commit()

                        updated = max(
                            result.rowcount,
                            0,
                        )

                        summary["locations_updated"] += updated
                        summary["pages_processed"] += 1

                        logger.info(
                            "LOCATION BACKFILL | %s | PAGE %s/%s | UPDATED %s",
                            state_label,
                            page,
                            total_pages,
                            updated,
                        )

                        page += 1

                    summary["states_processed"] += 1

                except Exception:

                    db.rollback()
                    summary["failed_pages"] += 1

                    logger.exception(
                        "LOCATION BACKFILL FAILED | %s",
                        state_label,
                    )

        logger.info(
            "LOCATION BACKFILL COMPLETE: %s",
            summary,
        )

        return summary

    finally:
        http.close()


# ============================================================
# CRAWL ATHLETE PROFILES
# ============================================================

async def scrape_profiles(
    urls: list[str],
    concurrency: int = 5,
) -> list[tuple[str, str | None, str | None]]:

    browser_config = BrowserConfig(
        headless=True,
        verbose=False,
    )

    run_config = CrawlerRunConfig(
        cache_mode=CacheMode.BYPASS,
        wait_until="commit",
        page_timeout=60000,
        delay_before_return_html=2,
        word_count_threshold=0,
    )

    semaphore = asyncio.Semaphore(concurrency)

    async with AsyncWebCrawler(
        config=browser_config
    ) as crawler:

        async def fetch(url):

            last_error = None

            for attempt in range(
                1,
                MAX_RETRIES + 1,
            ):

                try:

                    async with semaphore:

                        logger.info(
                            "CRAWL | %s | ATTEMPT %s/%s",
                            url,
                            attempt,
                            MAX_RETRIES,
                        )

                        result = await asyncio.wait_for(
                            crawler.arun(
                                url=url,
                                config=run_config,
                            ),
                            timeout=90,
                        )

                    if result.success and result.html:

                        return url, result.html, None

                    last_error = (
                        getattr(
                            result,
                            "error_message",
                            None,
                        )
                        or "Crawl returned no HTML"
                    )

                except Exception as exc:

                    last_error = str(exc)

                    logger.warning(
                        "CRAWL FAILED | %s | %s",
                        url,
                        exc,
                    )

                if attempt < MAX_RETRIES:

                    await asyncio.sleep(
                        attempt * 2
                    )

            return url, None, last_error

        return await asyncio.gather(
            *(fetch(url) for url in urls)
        )


# ============================================================
# SAVE ATHLETE TO POSTGRESQL
# ============================================================

def save_athlete_to_postgres(
    engine,
    url: str,
    html: str,
    fallback_location: str | None = None,
) -> str:

    athlete = extract_athlete_profile(
        html,
        url,
    )

    # AFI's directory already groups each profile by state. Use that
    # location when the profile itself does not expose one.
    if not athlete.get("location") and fallback_location:
        athlete["location"] = fallback_location

    valid, errors = validate_athlete(
        athlete
    )

    if not valid:

        raise ValueError(
            f"Validation failed for {url}: {errors}"
        )

    with SessionLocal(bind=engine) as db:

        saved = upsert_athlete_bundle(
            db,
            athlete,
        )

    status = saved["athlete_status"]

    logger.info(
        "SAVED | %s | DB ID %s | %s",
        athlete.get("name"),
        saved.get("athlete_id"),
        status,
    )

    return status


# ============================================================
# RETRY FAILED PROFILES
# ============================================================

def retry_failed_profiles(
    engine,
    state_value: str,
    state_label: str,
    checkpoint: dict[str, Any],
    concurrency: int,
    summary: dict[str, int],
) -> None:

    failed_urls = list(
        checkpoint.get("failed_urls", [])
    )

    if not failed_urls:
        return

    logger.info(
        "RETRY | %s | %s URLs",
        state_label,
        len(failed_urls),
    )

    results = asyncio.run(
        scrape_profiles(
            failed_urls,
            concurrency,
        )
    )

    remaining = []

    for url, html, error in results:

        if not html:

            remaining.append(url)

            logger.error(
                "RETRY FAILED | %s | %s",
                url,
                error,
            )

            continue

        try:

            status = save_athlete_to_postgres(
                engine,
                url,
                html,
                fallback_location=state_label,
            )

            summary["processed"] += 1

            summary[
                "inserted"
                if status == "inserted"
                else "updated"
            ] += 1

        except Exception:

            remaining.append(url)

            summary["failed"] += 1

            logger.exception(
                "RETRY SAVE FAILED | %s",
                url,
            )

    checkpoint["failed_urls"] = remaining

    save_checkpoint(
        state_value,
        checkpoint,
    )


# ============================================================
# STATE-WISE INGESTION
# ============================================================

def scrape_athletes_to_postgres(
    *,
    start_state_index: int = 0,
    start_page: int = 1,
    max_pages_per_state: int = 10000,
    max_athletes: int = 500,
    concurrency: int = 5,
) -> dict[str, Any]:

    if (
    start_state_index < 0
    or start_page < 1
    or max_pages_per_state < 1
    or (max_athletes is not None and max_athletes < 1)
    or concurrency < 1
    ):

        raise ValueError(
            "Invalid ingestion configuration."
        )

    engine = get_postgres_engine()

    http = create_http_session()

    summary = {
        "processed": 0,
        "inserted": 0,
        "updated": 0,
        "failed": 0,
        "skipped": 0,
    }

    try:

        states = discover_states(http)

        if start_state_index >= len(states):

            raise ValueError(
                f"State index {start_state_index} "
                f"outside {len(states)} discovered states."
            )

        for state_index, (
            state_value,
            state_label,
        ) in enumerate(states):

            if state_index < start_state_index:
                continue

            if max_athletes is not None and summary["processed"] >= max_athletes:
                break

            checkpoint = load_checkpoint(
                state_value
            )

            retry_failed_profiles(
                engine,
                state_value,
                state_label,
                checkpoint,
                concurrency,
                summary,
            )

            page = (
                max(
                    start_page,
                    int(checkpoint.get("next_page", 1)),
                )
                if state_index == start_state_index
                else int(checkpoint.get("next_page", 1))
            )

            pages_this_state = 0

            logger.info(
                "\n========== STATE %s/%s: %s | PAGE %s ==========",
                state_index + 1,
                len(states),
                state_label,
                page,
            )

            while (
    pages_this_state < max_pages_per_state
    and (
        max_athletes is None
        or summary["processed"] < max_athletes
    )
):

                try:
                    urls, total_pages = fetch_directory_page(
                        http,
                        state_value,
                        state_label,
                        page,
                    )

                except RuntimeError as exc:
                    if "No athletes found" in str(exc):
                        logger.info(
                            "STATE COMPLETE | %s | No more directory results at page %s",
                            state_label,
                            page,
                        )
                        break

                    raise

                if page > total_pages:

                    logger.info(
                        "STATE COMPLETE | %s",
                        state_label,
                    )

                    break

                if page in checkpoint["completed_pages"]:

                    page += 1

                    checkpoint["next_page"] = page

                    save_checkpoint(
                        state_value,
                        checkpoint,
                    )

                    pages_this_state += 1

                    continue

                if max_athletes is not None:
                    remaining = max_athletes - summary["processed"]
                    urls = urls[:remaining]

                if not urls:

                    logger.warning(
                        "No profile URLs found for %s page %s. "
                        "Stopping this state without marking it complete.",
                        state_label,
                        page,
                    )

                    break

                results = asyncio.run(
                    scrape_profiles(
                        urls,
                        concurrency,
                    )
                )

                page_failed = []

                for url, html, error in results:

                    if not html:

                        summary["failed"] += 1

                        page_failed.append(url)

                        logger.error(
                            "PROFILE CRAWL FAILED | %s | %s",
                            url,
                            error,
                        )

                        continue

                    try:

                        status = save_athlete_to_postgres(
                            engine,
                            url,
                            html,
                            fallback_location=state_label,
                        )

                        summary["processed"] += 1

                        summary[
                            "inserted"
                            if status == "inserted"
                            else "updated"
                        ] += 1

                    except Exception:

                        summary["failed"] += 1

                        page_failed.append(url)

                        logger.exception(
                            "PROFILE SAVE FAILED | %s",
                            url,
                        )

                existing_failed = set(
                    checkpoint.get("failed_urls", [])
                )

                existing_failed.update(page_failed)

                checkpoint["failed_urls"] = sorted(
                    existing_failed
                )

                checkpoint["completed_pages"] = sorted(
                    set(
                        checkpoint["completed_pages"]
                        + [page]
                    )
                )

                page += 1

                pages_this_state += 1

                checkpoint["next_page"] = page

                save_checkpoint(
                    state_value,
                    checkpoint,
                )

                logger.info(
                    "PAGE SAVED | %s | SUMMARY %s | NEXT PAGE %s",
                    state_label,
                    summary,
                    page,
                )

                if page > total_pages:
                    break

            logger.info(
                "STATE SUMMARY | %s | %s",
                state_label,
                summary,
            )

        logger.info(
            "FINAL INGESTION SUMMARY: %s",
            summary,
        )

        return summary

    finally:

        http.close()


# ============================================================
# SCRIPT ENTRY POINT
# ============================================================

if __name__ == "__main__":

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(message)s",
    )

    result = scrape_athletes_to_postgres(
    start_state_index=0,
    start_page=1,
    max_pages_per_state=10000,
    max_athletes=None,
    concurrency=2,
)

    location_result = backfill_missing_locations()

    print(result)
    print({"location_backfill": location_result})
