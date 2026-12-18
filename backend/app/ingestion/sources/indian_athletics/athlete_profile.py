from __future__ import annotations

import logging
import re
from datetime import datetime
from typing import Any
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup

from app.ingestion.sources.indian_athletics.athlete_directory import (
    create_http_session,
)

logger = logging.getLogger(__name__)

OFFICIAL_HOSTS = {
    "indianathletics.in",
    "www.indianathletics.in",
}


# =========================================================
# 1. COMMON HELPERS
# =========================================================

def clean_text(value: str | None) -> str | None:
    if not value:
        return None

    value = " ".join(value.split())
    return value or None


def normalize_header(value: str | None) -> str:
    return re.sub(
        r"\s+",
        " ",
        (value or "").strip()
    ).casefold()


def parse_afi_date(value: str | None) -> str | None:
    """Convert AFI dates into ISO format."""

    if not value:
        return None

    value = value.strip()

    for fmt in (
        "%d %b %Y",
        "%d %B %Y",
        "%Y-%m-%d",
    ):
        try:
            return datetime.strptime(
                value,
                fmt,
            ).date().isoformat()
        except ValueError:
            continue

    return None


def parse_wind(value: str | None) -> str | None:
    if not value:
        return None

    match = re.search(
        r"[+-]\d+(?:\.\d+)?",
        value,
    )

    return match.group(0) if match else None


def clean_mark(value: str | None) -> str | None:
    if not value:
        return None

    value = re.sub(
        r"\s*\([+-]\d+(?:\.\d+)?\)\s*",
        "",
        value,
    )

    return value.strip() or None


def get_value(
    record: dict,
    *aliases: str,
) -> str | None:

    normalized = {
        normalize_header(key): value
        for key, value in record.items()
    }

    for alias in aliases:
        value = normalized.get(
            normalize_header(alias)
        )

        if value:
            return clean_text(value)

    return None


# =========================================================
# 2. PROFILE FACTS
# =========================================================

def get_fact(
    soup: BeautifulSoup,
    label: str,
) -> str | None:

    # New AFI profile layout
    for item in soup.select("dl.afr-pv-facts div"):
        heading = item.find("dt")
        value = item.find("dd")

        if not heading or not value:
            continue

        heading_text = clean_text(
            heading.get_text(" ", strip=True)
        )

        if heading_text and heading_text.casefold() == label.casefold():
            return clean_text(
                value.get_text(" ", strip=True)
            )

    # Legacy AFI profile layout
    for item in soup.select("ul.afr-cover-facts li"):
        heading = item.find("b")

        if not heading:
            continue

        heading_text = clean_text(
            heading.get_text(" ", strip=True)
        )

        if heading_text and heading_text.casefold() == label.casefold():
            value = item.get_text(
                " ",
                strip=True,
            ).replace(
                heading.get_text(" ", strip=True),
                "",
                1,
            )

            return clean_text(value)

    return None

# =========================================================
# 3. TABLE EXTRACTION
# =========================================================

def get_table_records(table) -> list[dict[str, str | None]]:
    """Extract records from tables having column headers."""

    headers = [
        clean_text(
            th.get_text(" ", strip=True)
        )
        for th in table.find_all("th")
    ]

    headers = [
        header for header in headers
        if header
    ]

    if not headers:
        return []

    records = []

    for row in table.find_all("tr"):

        cells = row.find_all("td")

        if not cells:
            continue

        values = [
            clean_text(
                cell.get_text(" ", strip=True)
            )
            for cell in cells
        ]

        if len(values) != len(headers):
            continue

        records.append(
            dict(zip(headers, values))
        )

    return records


def get_tables_by_headers(
    soup: BeautifulSoup,
) -> list[dict[str, Any]]:

    tables = []

    for table in soup.find_all("table"):

        headers = [
            clean_text(
                th.get_text(" ", strip=True)
            )
            for th in table.find_all("th")
        ]

        headers = [
            header for header in headers
            if header
        ]

        if not headers:
            continue

        records = get_table_records(table)

        tables.append({
            "headers": headers,
            "records": records,
            "element": table,
        })

    return tables


# =========================================================
# 4. EVENT IDENTIFICATION
# =========================================================

def get_table_event(table) -> str | None:

    event_pattern = re.compile(
        r"(?:"
        r"\b\d{1,2}\s*x\s*\d{2,5}\s*(?:m|metres?)\s*relay\b|"
        r"\b\d{2,5}\s*(?:m|metres?)\b|"
        r"\blong jump\b|triple jump|high jump|"
        r"pole vault|javelin throw|shot put|"
        r"discus throw|hammer throw|"
        r"steeplechase|hurdles|"
        r"heptathlon|decathlon|"
        r"marathon|race walk|"
        r"\brelay\b"
        r")",
        re.IGNORECASE,
    )

    # Search nearest preceding heading first.
    for element in table.find_all_previous(
        ["h1", "h2", "h3", "h4", "h5", "h6"]
    ):

        heading = clean_text(
            element.get_text(" ", strip=True)
        )

        if heading and event_pattern.search(heading):
            return heading

    return None


# =========================================================
# 5. COMPETITION RESULT EXTRACTION
# =========================================================

def extract_competition_results(
    tables: list[dict[str, Any]],
    canonical_url: str,
) -> list[dict[str, Any]]:

    results_by_key = {}

    for table_info in tables:
        for row in table_info["records"]:

            event = get_value(row, "Event")
            competition = get_value(row, "Competition")

            raw_mark = get_value(
                row,
                "Time / mark",
                "Time",
                "Mark",
            )

            result_date = parse_afi_date(
                get_value(row, "Date")
            )

            if not all([event, competition, raw_mark, result_date]):
                continue

            # PB is a marker, not part of the event name.
            event = re.sub(
                r"\s+PB$",
                "",
                event,
                flags=re.IGNORECASE,
            ).strip()

            mark = clean_mark(raw_mark)

            if not mark:
                continue

            round_name = get_value(row, "Round")

            # "#" represents a table ranking, not necessarily
            # the athlete's actual finishing position.
            position = get_value(
                row,
                "Place",
                "Position",
            )

            result = {
                "result_date": result_date,
                "competition_name": competition,
                "event": event,
                "round": round_name,
                "finish_position": position,
                "mark": mark,
                "wind": (
                    get_value(row, "Wind")
                    or parse_wind(raw_mark)
                ),
                "venue": get_value(row, "Venue"),
                "source_url": canonical_url,
            }

            key = (
                result_date,
                competition.casefold(),
                event.casefold(),
                mark.casefold(),
            )

            existing = results_by_key.get(key)

            if existing is None:
                results_by_key[key] = result
            else:
                # Keep the more complete version of a duplicate.
                for field, value in result.items():
                    if value and not existing.get(field):
                        existing[field] = value

    return list(results_by_key.values())

# =========================================================
# 6. SEASON BEST EXTRACTION
# =========================================================

def extract_season_bests(
    tables: list[dict[str, Any]],
    primary_event: str | None,
    canonical_url: str,
) -> list[dict[str, Any]]:

    bests_by_key = {}

    for table_info in tables:

        headers = {
            normalize_header(header)
            for header in table_info["headers"]
        }

        required_headers = {
            "year",
            "best",
            "competition",
        }

        if not required_headers.issubset(headers):
            continue

        table_event = get_table_event(
            table_info["element"]
        )

        if not table_event:
            logger.warning(
                "Season-best table has no identifiable event: %s",
                canonical_url,
            )

            continue

        for row in table_info["records"]:

            year = get_value(
                row,
                "Year",
            )

            raw_mark = get_value(
                row,
                "Best",
            )

            competition = get_value(
                row,
                "Competition",
            )

            if not year or not year.isdigit():
                continue

            if not raw_mark:
                continue

            season_year = int(year)

            if season_year < 1900 or season_year > 2100:
                continue

            mark = clean_mark(raw_mark)

            if not mark:
                continue

            key = (
                season_year,
                table_event.casefold(),
            )

            record = {
                "season_year": season_year,
                "event": table_event,
                "mark": mark,
                "wind": (
                    get_value(row, "Wind")
                    or parse_wind(raw_mark)
                ),
                "competition_name": competition,
                "result_date": None,
                "venue": None,
            }

            existing = bests_by_key.get(key)

            if existing is None:
                bests_by_key[key] = record

            elif not existing.get("competition_name") and competition:
                existing["competition_name"] = competition

    return list(bests_by_key.values())


# =========================================================
# 7. PERSONAL BEST EXTRACTION
# =========================================================

def extract_personal_best(
    soup: BeautifulSoup,
    tables: list[dict[str, Any]],
    competition_results: list[dict[str, Any]] | None = None,
) -> tuple[str | None, str | None, str | None]:

    personal_best = None
    personal_best_date = None
    personal_best_venue = None

    # Extract PB from AFI PB marker.
    for table_info in tables:

        for row in table_info["records"]:

            event = get_value(row, "Event")

            if not event:
                continue

            if not re.search(r"\bPB$", event, re.IGNORECASE):
                continue

            mark = clean_mark(
                get_value(
                    row,
                    "Time / mark",
                    "Time",
                    "Mark",
                )
            )

            if not mark:
                continue

            personal_best = mark

            personal_best_date = parse_afi_date(
                get_value(row, "Date")
            )

            personal_best_venue = get_value(
                row,
                "Venue",
                "Location",
                "Stadium",
            )

            break

        if personal_best:
            break

    # Look for matching competition result.
    if personal_best and competition_results:

        for result in competition_results:

            if (
                result.get("mark") == personal_best
                and result.get("result_date") == personal_best_date
            ):

                if result.get("venue"):
                    personal_best_venue = result["venue"]

                break

    # Fallback to profile personal-best text.
    if not personal_best:

        pb_element = (
            soup.select_one("p.afr-cover-line")
            or soup.select_one(".afi-prof__personal-best")
        )

        if pb_element:

            pb_text = clean_text(
                pb_element.get_text(" ", strip=True)
            )

            if pb_text:

                match = re.search(
                    r"Personal best\s+([^\sÂ·]+)",
                    pb_text,
                    re.IGNORECASE,
                )

                if match:
                    personal_best = clean_mark(match.group(1))

    return (
        personal_best,
        personal_best_date,
        personal_best_venue,
    )

# =========================================================
# 8. MAIN ATHLETE PROFILE EXTRACTION
# =========================================================

def extract_athlete_profile(
    html: str,
    profile_url: str,
) -> dict[str, Any]:

    soup = BeautifulSoup(
        html,
        "html.parser",
    )

    parsed_url = urlparse(profile_url)

    if parsed_url.hostname not in OFFICIAL_HOSTS:
        raise ValueError(
            "Profile URL is not from the official AFI website"
        )

    canonical_url = (
        profile_url.split("?")[0].rstrip("/") + "/"
    )

    # -----------------------------------------------------
    # ATHLETE NAME
    # -----------------------------------------------------

    name_element = (
    soup.select_one("h1.afr-cover-name")
    or soup.select_one("h1.afi-prof__name")
    or soup.select_one("h1.afr-pv-name")
    )

    if not name_element:
        raise ValueError(
            "Could not extract athlete name"
        )

    name = clean_text(
        name_element.get_text(" ", strip=True)
    )

    if not name or name.lower() == "athlete profile":
        raise ValueError(
            "Invalid athlete name"
        )

    # -----------------------------------------------------
    # LOCATION, EVENT AND CATEGORY
    # -----------------------------------------------------

    location = None
    event = None
    category = None
    age = None

    state_element = (
    soup.select_one("span.afr-pv-state")
    or soup.select_one("span.afr-cover-state")
    )

    if state_element:
        location = clean_text(
            state_element.get_text(" ", strip=True)
        )

    cover_text = soup.select_one(
        ".afr-cover-text"
    )

    if cover_text:

        event_element = cover_text.select_one(
            ".afr-cover-kicker span:not(.afr-cover-state)"
        )

        if event_element:
            event = clean_text(
                event_element.get_text(" ", strip=True)
            )

        category = event

    legacy_meta = soup.select_one(
        ".afi-prof__meta"
    )

    if legacy_meta:

        metadata = [
            clean_text(part)
            for part in legacy_meta.get_text(
                " ",
                strip=True,
            ).split("Â·")
        ]

        metadata = [
            item for item in metadata
            if item
        ]

        if len(metadata) >= 1 and not location:
            location = metadata[0]

        if len(metadata) >= 2 and not category:
            category = metadata[1]

        if len(metadata) >= 3:
            age_match = re.search(
                r"(\d+)\s*years?",
                metadata[2],
                re.IGNORECASE,
            )

            if age_match:
                age = int(age_match.group(1))

    # -----------------------------------------------------
    # AFI UID, DOB AND AGE
    # -----------------------------------------------------

    afi_id = get_fact(
        soup,
        "UID",
    )

    dob_text = get_fact(
        soup,
        "Born",
    )

    age_text = get_fact(
        soup,
        "Age",
    )

    if age is None and age_text:
        try:
            age = int(age_text)
        except ValueError:
            age = None

    date_of_birth = parse_afi_date(
        dob_text
    )

    # -----------------------------------------------------
    # EXTRACT TABLES
    # -----------------------------------------------------

    tables = get_tables_by_headers(
        soup
    )


    results = extract_competition_results(
        tables,
        canonical_url,
    )

    season_bests = extract_season_bests(
        tables,
        event,
        canonical_url,
    )

    (
        personal_best,
        personal_best_date,
        personal_best_venue,
    ) = extract_personal_best(
    soup,
    tables,
    results,
    )

    logger.info(
        "Extracted %s: results=%s, season_bests=%s",
        name,
        len(results),
        len(season_bests),
    )

    # -----------------------------------------------------
    # RETURN NORMALIZED ATHLETE RECORD
    # -----------------------------------------------------

    return {
        "afi_athlete_id": afi_id,
        "name": name,
        "location": location,
        "category": category,
        "age": age,
        "event": event,
        "personal_best": personal_best,
        "personal_best_date": personal_best_date,
        "personal_best_venue": personal_best_venue,
        "profile_url": canonical_url,
        "source_url": canonical_url,
        "source": "AFI",
        "date_of_birth": date_of_birth,
        "results": results,
        "season_bests": season_bests,
    }


# =========================================================
# 9. FETCH ATHLETE PROFILE
# =========================================================

def fetch_athlete_profile(
    profile_url: str,
    session: requests.Session | None = None,
) -> dict[str, Any]:

    owns_session = session is None

    if session is None:
        session = create_http_session()

    try:

        response = session.get(
            profile_url,
            timeout=(10, 45),
        )

        response.raise_for_status()

        return extract_athlete_profile(
            response.text,
            response.url,
        )

    finally:

        if owns_session:
            session.close()
