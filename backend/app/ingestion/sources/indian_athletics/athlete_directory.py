"""Rate-limited importer for the official Indian athletics directory."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import logging
import re
import time
from typing import Any
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from app.db.connections import get_mongo_client
from app.repositories.raw_athlete_repository import (
    get_directory_checkpoint,
    save_directory_checkpoint,
    save_raw_athletes,
)

DIRECTORY_URL = "https://indianathletics.in/athlete-profiles/"
OFFICIAL_HOST = "indianathletics.in"
ATHLETE_PATH = re.compile(r"^/(?:athlete|athlete-profile)/[^/]+/?$")
logger = logging.getLogger(__name__)


def create_http_session() -> requests.Session:
    """Create a polite HTTP client with retries for temporary server errors."""
    retry = Retry(
        total=5,
        backoff_factor=2,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=("GET",),
        respect_retry_after_header=True,
    )
    adapter = HTTPAdapter(max_retries=retry)
    session = requests.Session()
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    session.headers.update(
        {
            "User-Agent": "Khelpulse-Sports-Intelligence/0.1 (public athlete directory importer)",
            "Accept": "text/html,application/xhtml+xml",
        }
    )
    return session


def page_url(page_number: int) -> str:
    """Build the official directory URL for a page number."""
    if page_number <= 1:
        return DIRECTORY_URL
    return f"{DIRECTORY_URL}?apage={page_number}"

def parse_directory_page(html: str, source_url: str) -> tuple[list[dict[str, Any]], int]:
    """Extract athlete profile links and determine the directory page count."""
    soup = BeautifulSoup(html, "html.parser")
    visible_text = " ".join(soup.stripped_strings)

    # Try to identify the total number of pages from visible text.
    page_match = re.search(
        r"\bpage\s+\d+\s+of\s+([\d,]+)",
        visible_text,
        re.I,
    )

    total_pages = (
        int(page_match.group(1).replace(",", ""))
        if page_match
        else 6906
    )

    records: list[dict[str, Any]] = []
    seen: set[str] = set()
    fetched_at = datetime.now(timezone.utc)

    for link in soup.find_all("a", href=True):
        absolute_url = urljoin(source_url, link["href"])
        parsed = urlparse(absolute_url)

        if parsed.hostname not in {
            OFFICIAL_HOST,
            f"www.{OFFICIAL_HOST}",
        }:
            continue

        if not ATHLETE_PATH.fullmatch(parsed.path):
            continue

        source_id = parsed.path.rstrip("/")

        if source_id in seen:
            continue

        listing_text = " ".join(link.stripped_strings).strip()

        if not listing_text:
            continue

        seen.add(source_id)

        records.append(
            {
                "_id": source_id,
                "source": "athletics_federation_of_india",
                "source_record_id": source_id.rsplit("/", 1)[-1],
                "source_url": absolute_url,
                "first_listed_on_page_url": source_url,
                "fetched_at": fetched_at,
                "raw": {
                    "directory_entry_text": listing_text
                },
            }
        )

    return records, total_pages


def scrape_directory(
    *, start_page: int | None = None, max_pages: int | None = None, delay: float = 1.5
) -> int:
    """Fetch directory pages in order and upsert records into MongoDB.

    With no explicit start page, an interrupted run resumes from its checkpoint.
    A completed run starts over at page one so it can refresh the source data.
    """
    if delay < 1.0:
        raise ValueError("Delay must be at least 1 second to avoid rapid requests")
    if max_pages is not None and max_pages < 1:
        raise ValueError("Maximum pages must be at least 1")
    get_mongo_client().admin.command("ping")

    checkpoint = get_directory_checkpoint()
    if start_page is None:
        if checkpoint and checkpoint.get("status") == "in_progress":
            start_page = int(checkpoint.get("last_completed_page", 0)) + 1
        else:
            start_page = 1
    if start_page < 1:
        raise ValueError("Start page must be at least 1")

    session = create_http_session()
    total_saved = 0
    total_pages: int | None = None

    try:
        for page in range(start_page, (max_pages + start_page) if max_pages else 10**9):
            source_url = page_url(page)
            logger.info("Fetching athlete directory page %s", page)
            response = session.get(source_url, timeout=(10, 45))
            response.raise_for_status()

            records, discovered_total_pages = parse_directory_page(
                response.text, response.url
            )
            if total_pages is None:
                total_pages = discovered_total_pages
            if page > total_pages:
                logger.info("Reached the end of the athlete directory at page %s", total_pages)
                break
            if not records:
                raise ValueError(f"No athlete links found on directory page {page}")

            total_saved += save_raw_athletes(records)
            status = "completed" if page >= total_pages else "in_progress"
            save_directory_checkpoint(
                page=page, total_pages=total_pages, status=status
            )
            logger.info(
                "Page %s/%s: processed %s athlete links",
                page,
                total_pages,
                len(records),
            )

            if page >= total_pages or (
                max_pages is not None and page >= start_page + max_pages - 1
            ):
                break
            time.sleep(delay)
    finally:
        session.close()

    logger.info("Athlete directory import finished; %s records inserted or refreshed", total_saved)
    return total_saved


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    parser = argparse.ArgumentParser(
        description="Import official athlete directory records to MongoDB"
    )
    parser.add_argument("--start-page", type=int, help="Page number to start from")
    parser.add_argument(
        "--max-pages",
        type=int,
        help="Limit this run to a number of pages; omit to process the full directory",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=1.5,
        help="Seconds to wait between requests (minimum 1; default 1.5)",
    )
    args = parser.parse_args()
    scrape_directory(
        start_page=args.start_page,
        max_pages=args.max_pages,
        delay=args.delay,
    )


if __name__ == "__main__":
    main()
