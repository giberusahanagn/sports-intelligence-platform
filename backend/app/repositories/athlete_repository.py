from datetime import date, datetime

from sqlalchemy import select, func
from sqlalchemy.orm import Session

from app.models.athlete import Athlete
from app.models.athlete_result import AthleteResult
from app.models.athlete_season_best import AthleteSeasonBest


def parse_date(value):
    """
    Convert an ISO date or datetime value to Python date.
    """

    if not value:
        return None

    if isinstance(value, datetime):
        return value.date()

    if isinstance(value, date):
        return value

    return date.fromisoformat(str(value).strip()[:10])


def normalize_text(value):
    """
    Normalize text by removing leading and trailing whitespace.
    """

    if value is None:
        return None

    value = str(value).strip()

    return value if value else None


def upsert_athlete(
    session: Session,
    record: dict,
) -> tuple[Athlete, str]:

    """
    Insert or update an athlete using AFI ID or profile URL.

    AFI ID is the preferred external identifier.
    Profile URL is used as a fallback identifier.
    """

    name = normalize_text(
        record.get("athlete_name")
        or record.get("name")
    )

    profile_url = normalize_text(
        record.get("profile_url")
        or record.get("source_url")
    )

    afi_id = normalize_text(
        record.get("afi_athlete_id")
    )

    if not name:
        raise ValueError("Athlete name is required")

    if not profile_url:
        raise ValueError("Athlete profile URL is required")

    existing_by_afi = None
    existing_by_url = None

    # Find athlete using AFI ID.
    if afi_id:
        existing_by_afi = session.scalar(
            select(Athlete).where(
                Athlete.afi_athlete_id == afi_id
            )
        )

    # Find athlete using profile URL.
    existing_by_url = session.scalar(
        select(Athlete).where(
            Athlete.profile_url == profile_url
        )
    )

    # Prevent AFI ID and profile URL from identifying
    # two different athlete records.
    if (
        existing_by_afi is not None
        and existing_by_url is not None
        and existing_by_afi.id != existing_by_url.id
    ):
        raise ValueError(
            "AFI ID and profile URL belong to different athlete records"
        )

    existing = existing_by_afi or existing_by_url

    if existing:

        # Prevent assigning a different AFI ID to an
        # existing profile URL.
        if (
            afi_id
            and existing.afi_athlete_id
            and existing.afi_athlete_id != afi_id
        ):
            raise ValueError(
                "AFI ID conflicts with the existing athlete record"
            )

        values = {
            "afi_athlete_id": afi_id,
            "name": name,
            "location": normalize_text(record.get("location")),
            "category": normalize_text(record.get("category")),
            "age": record.get("age"),
            "event": normalize_text(record.get("event")),
            "personal_best": normalize_text(
                record.get("personal_best")
            ),
            "personal_best_date": parse_date(
                record.get("personal_best_date")
            ),
            "personal_best_venue": normalize_text(
                record.get("personal_best_venue")
            ),
            "date_of_birth": parse_date(
                record.get("date_of_birth")
            ),
            "profile_url": profile_url,
            "source": normalize_text(
                record.get("source")
            ) or "AFI",
        }

        for field, value in values.items():

            # Do not overwrite existing information
            # with missing values from a partial scrape.
            if value is not None:
                setattr(existing, field, value)

        return existing, "updated"

    athlete = Athlete(
        afi_athlete_id=afi_id,
        name=name,
        location=normalize_text(record.get("location")),
        category=normalize_text(record.get("category")),
        age=record.get("age"),
        event=normalize_text(record.get("event")),
        personal_best=normalize_text(
            record.get("personal_best")
        ),
        personal_best_date=parse_date(
            record.get("personal_best_date")
        ),
        personal_best_venue=normalize_text(
            record.get("personal_best_venue")
        ),
        date_of_birth=parse_date(
            record.get("date_of_birth")
        ),
        profile_url=profile_url,
        source=normalize_text(
            record.get("source")
        ) or "AFI",
    )

    session.add(athlete)

    session.flush()

    return athlete, "inserted"



def upsert_athlete_results(
    session: Session,
    athlete_id: int,
    results: list[dict],
) -> dict:
    """
    Insert or update competition results.

    Identity:
    athlete + competition + event + round + date
    + finish position + mark + wind.

    Prevents duplicate records within the same import batch
    while preserving different marks and result statuses.
    """

    inserted = 0
    updated = 0
    skipped = 0

    seen_keys = set()

    for record in results:
        result_date = parse_date(record.get("result_date"))

        competition_name = normalize_text(
            record.get("competition_name")
        )
        event = normalize_text(record.get("event"))
        result_round = normalize_text(record.get("round"))
        finish_position = normalize_text(
            record.get("finish_position")
        )
        mark = normalize_text(record.get("mark"))
        wind = normalize_text(record.get("wind"))

        key = (
            athlete_id,
            competition_name,
            event,
            result_round,
            result_date,
            finish_position,
            mark,
            wind,
        )

        # Avoid inserting the same source result twice
        # within the current import batch.
        if key in seen_keys:
            skipped += 1
            continue

        seen_keys.add(key)

        conditions = [
            AthleteResult.athlete_id == athlete_id,
            AthleteResult.competition_name == competition_name,
            AthleteResult.event == event,
            AthleteResult.round == result_round,
            AthleteResult.result_date == result_date,
            AthleteResult.finish_position == finish_position,
            AthleteResult.mark == mark,
            AthleteResult.wind == wind,
        ]

        existing = session.scalars(
            select(AthleteResult)
            .where(*conditions)
            .order_by(AthleteResult.id)
        ).first()

        values = {
            "competition_name": competition_name,
            "event": event,
            "round": result_round,
            "finish_position": finish_position,
            "mark": mark,
            "wind": wind,
            "result_date": result_date,
            "venue": normalize_text(record.get("venue")),
            "source_url": normalize_text(record.get("source_url")),
        }

        if existing:
            for field, value in values.items():
                if value is not None:
                    setattr(existing, field, value)

            updated += 1

        else:
            session.add(
                AthleteResult(
                    athlete_id=athlete_id,
                    **values,
                )
            )
            inserted += 1

    return {
        "inserted": inserted,
        "updated": updated,
        "skipped": skipped,
    }


def upsert_athlete_season_bests(
    session: Session,
    athlete_id: int,
    season_bests: list[dict],
) -> dict:

    """
    Insert or update season-best records.

    Unique identity:
    athlete + season year + event.
    """

    inserted = 0
    updated = 0

    seen_keys = set()

    for record in season_bests:

        season_year_value = record.get("season_year")

        event = normalize_text(
            record.get("event")
        )

        if not season_year_value or not event:

            raise ValueError(
                "Season year and event are required "
                "for season-best records"
            )

        season_year = int(season_year_value)

        # Normalize event for duplicate checking.
        key = (
            athlete_id,
            season_year,
            event.casefold(),
        )

        if key in seen_keys:
            continue

        seen_keys.add(key)

        # Match event names without case or whitespace
        # differences.
        existing = session.scalar(
            select(AthleteSeasonBest).where(
                AthleteSeasonBest.athlete_id == athlete_id,
                AthleteSeasonBest.season_year == season_year,
                func.lower(
                    func.trim(AthleteSeasonBest.event)
                ) == event.casefold(),
            )
        )

        values = {
            "mark": normalize_text(record.get("mark")),
            "wind": normalize_text(record.get("wind")),
            "result_date": parse_date(
                record.get("result_date")
            ),
            "venue": normalize_text(record.get("venue")),
        }

        if existing:

            for field, value in values.items():

                if value is not None:
                    setattr(existing, field, value)

            updated += 1

        else:

            session.add(
                AthleteSeasonBest(
                    athlete_id=athlete_id,
                    season_year=season_year,
                    event=event,
                    **values,
                )
            )

            inserted += 1

    return {
        "inserted": inserted,
        "updated": updated,
    }


def upsert_athlete_bundle(
    session: Session,
    record: dict,
) -> dict:

    """
    Save athlete, competition results and season bests
    in one transaction.

    If any operation fails, all changes are rolled back.
    """

    try:

        athlete, athlete_status = upsert_athlete(
            session,
            record,
        )

        results = upsert_athlete_results(
            session,
            athlete.id,
            record.get("results", []),
        )

        season_bests = upsert_athlete_season_bests(
            session,
            athlete.id,
            record.get("season_bests", []),
        )

        session.commit()

        return {
            "athlete_id": athlete.id,
            "athlete_status": athlete_status,
            "results": results,
            "season_bests": season_bests,
        }

    except Exception:

        session.rollback()

        raise