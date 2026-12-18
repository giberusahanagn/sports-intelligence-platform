
import json
import re
import time
from pathlib import Path
from urllib.parse import urljoin, urlparse, parse_qs, urlencode, urlunparse

import requests
from bs4 import BeautifulSoup


BASE_URL = "https://indianathletics.in"

SOURCES = {
    "afi_level_1": {
        "url": f"{BASE_URL}/level-1-coaches/",
        "category": "AFI Level 1 Coach",
    },
    "afi_coach_profiles": {
        "url": f"{BASE_URL}/coach-profile-page/",
        "category": "AFI Coach Profile",
    },
    "afi_pre_level_1": {
        "url": f"{BASE_URL}/afi-pre-level-1/",
        "category": "AFI Pre Level 1 Coach",
    },
    "afi_coaches_staff": {
        "url": f"{BASE_URL}/coaches-profiles/",
        "category": "AFI Coaching Staff",
    },
}
MAX_PAGES = 4
REQUEST_DELAY = 1.5
TIMEOUT = 30

OUTPUT_DIR = (
    Path(__file__).resolve().parents[4]
    / "data"
    / "raw"
)

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    )
}


def clean_text(text):
    if not text:
        return ""

    return re.sub(r"\s+", " ", text).strip()


def fetch_page(url):
    print(f"\nFetching: {url}")

    response = requests.get(
        url,
        headers=HEADERS,
        timeout=TIMEOUT,
    )

    response.raise_for_status()

    return response.text


def get_page_url(base_url, page_number):
    """
    AFI directory pagination commonly uses the apage parameter.
    Page 1 uses the base URL.
    """
    if page_number == 1:
        return base_url

    parsed = urlparse(base_url)
    query = parse_qs(parsed.query)

    query["apage"] = [str(page_number)]

    return urlunparse(
        parsed._replace(
            query=urlencode(query, doseq=True)
        )
    )


def get_image_url(card):
    image = card.find("img")

    if not image:
        return None

    image_url = (
        image.get("data-src")
        or image.get("data-lazy-src")
        or image.get("data-original")
        or image.get("src")
    )

    if not image_url:
        return None

    if image_url.startswith("data:"):
        return None

    return urljoin(BASE_URL, image_url)


def name_from_image_url(image_url):
    """
    Fallback:
    1_soma_biswas.jpg -> Soma Biswas
    2_Rudra_Pratim.jpg -> Rudra Pratim
    """
    if not image_url:
        return None

    filename = urlparse(image_url).path.split("/")[-1]

    filename = re.sub(
        r"\.(jpg|jpeg|png|webp)$",
        "",
        filename,
        flags=re.IGNORECASE,
    )

    filename = re.sub(r"^\d+[_-]*", "", filename)

    name = filename.replace("_", " ").replace("-", " ")
    name = clean_text(name)

    if not name:
        return None

    return name.title()


def find_coach_name(link, card):
    """
    Find the closest previous coach heading inside the card.
    """
    headings = link.find_all_previous(
        ["h2", "h3", "h4", "h5"]
    )

    for heading in headings:
        if heading not in card.descendants:
            continue

        name = clean_text(
            heading.get_text(" ", strip=True)
        )

        if not name:
            continue

        if name.lower() in {
            "coaches",
            "coach",
            "coach profile page",
            "coaches profiles",
            "level 1 coaches",
        }:
            continue

        return name

    # Fallback to image filename if heading was not found
    image_url = get_image_url(card)

    return name_from_image_url(image_url)


def find_coach_card(link):
    """
    Find the smallest ancestor containing both:
    - the FULL PROFILE link
    - a coach heading
    """
    current = link

    for _ in range(8):
        if current.parent is None:
            break

        current = current.parent

        headings = current.find_all(
            ["h2", "h3", "h4", "h5"]
        )

        previous_headings = link.find_all_previous(
            ["h2", "h3", "h4", "h5"]
        )

        for heading in previous_headings:
            if heading in current.descendants:
                return current

        if headings and current.name in {
            "article",
            "li",
            "div",
            "section",
        }:
            # Keep searching upward only if needed
            continue

    return link.parent or link


def extract_coaches_from_page(
    html,
    source_url,
    source_category,
    page_number,
):
    soup = BeautifulSoup(
        html,
        "html.parser",
    )

    coaches = []

    profile_links = soup.find_all(
        "a",
        href=True,
    )

    for link in profile_links:
        link_text = clean_text(
            link.get_text(" ", strip=True)
        )

        if "FULL PROFILE" not in link_text.upper():
            continue

        profile_url = urljoin(
            BASE_URL,
            link["href"],
        )

        card = find_coach_card(link)

        name = find_coach_name(
            link,
            card,
        )

        if not name:
            print(
                "Skipping profile because name "
                "could not be extracted:",
                profile_url,
            )
            continue

        image_url = get_image_url(card)

        coaches.append({
            "name": name,
            "profile_url": profile_url,
            "image_url": image_url,
            "source_category": source_category,
            "source_name": (
                "Athletics Federation of India"
            ),
            "source_url": source_url,
            "directory_page": page_number,
        })

    return coaches


def deduplicate_coaches(coaches):
    unique = []
    seen = set()

    for coach in coaches:
        profile_url = coach.get("profile_url")

        if profile_url:
            key = profile_url.rstrip("/").lower()
        else:
            key = clean_text(
                coach.get("name", "")
            ).lower()

        if not key or key in seen:
            continue

        seen.add(key)
        unique.append(coach)

    return unique


def collect_source(source_key, source_config):
    base_url = source_config["url"]
    source_category = source_config["category"]

    all_coaches = []

    for page_number in range(1, MAX_PAGES + 1):
        page_url = get_page_url(
            base_url,
            page_number,
        )

        try:
            html = fetch_page(page_url)

            coaches = extract_coaches_from_page(
                html=html,
                source_url=base_url,
                source_category=source_category,
                page_number=page_number,
            )

            print(
                f"Records found on page {page_number}: "
                f"{len(coaches)}"
            )

            all_coaches.extend(coaches)

        except requests.RequestException as error:
            print(
                f"Failed to fetch page {page_number}:",
                error,
            )

        time.sleep(REQUEST_DELAY)

    unique_coaches = deduplicate_coaches(
        all_coaches
    )

    output_file = (
        OUTPUT_DIR
        / source_config["output"]
    )

    output_file.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    with output_file.open(
        "w",
        encoding="utf-8",
    ) as file:
        json.dump(
            unique_coaches,
            file,
            indent=4,
            ensure_ascii=False,
        )

    print("\nSource:", source_key)
    print("Collected:", len(all_coaches))
    print("Unique coaches:", len(unique_coaches))
    print("Saved to:", output_file)

    return unique_coaches



def collect_all_coaches():
    all_coaches = []

    for source_key, source_config in SOURCES.items():
        coaches = collect_source(
            source_key,
            source_config,
        )

        all_coaches.extend(coaches)

    merged_coaches = {}
    name_only_records = []

    for coach in all_coaches:
        profile_url = coach.get("profile_url")

        if profile_url:
            key = profile_url.rstrip("/").lower()
        else:
            key = clean_text(
                coach.get("name", "")
            ).lower()

        if not key:
            continue

        if key not in merged_coaches:
            coach["source_categories"] = [
                coach.get("source_category", "Unknown")
            ]

            merged_coaches[key] = coach

        else:
            existing = merged_coaches[key]

            category = coach.get(
                "source_category",
                "Unknown",
            )

            if category not in existing["source_categories"]:
                existing["source_categories"].append(
                    category
                )

            # Keep an image if the first record had none
            if not existing.get("image_url") and coach.get("image_url"):
                existing["image_url"] = coach["image_url"]

    final_coaches = list(
        merged_coaches.values()
    )

    output_file = (
        OUTPUT_DIR / "coaches.json"
    )

    output_file.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    with output_file.open(
        "w",
        encoding="utf-8",
    ) as file:
        json.dump(
            final_coaches,
            file,
            indent=4,
            ensure_ascii=False,
        )

    print("\n========== COACH COLLECTION ==========")
    print("Total source records:", len(all_coaches))
    print("Unique coaches:", len(final_coaches))
    print("Saved to:", output_file)
    print("=====================================")

    return final_coaches


if __name__ == "__main__":
    collect_all_coaches()
