
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.db.connections import get_db_session
from app.models.coach import Coach

router = APIRouter(
    prefix="/api/v1/coaches",
    tags=["coaches"],
)


@router.get("")
def get_coaches(
    q: str | None = Query(default=None, description="Search coach name"),
    category: str | None = Query(default=None, description="Filter by category"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    session: Session = Depends(get_db_session),
):
    query = session.query(Coach)

    if q:
        query = query.filter(Coach.name.ilike(f"%{q.strip()}%"))

    if category and category.lower() != "all":
        query = query.filter(Coach.source_category == category)

    total = query.count()

    coaches = (
        query.order_by(Coach.name.asc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    categories = [
        item[0]
        for item in (
            session.query(Coach.source_category)
            .distinct()
            .order_by(Coach.source_category)
            .all()
        )
    ]

    return {
        "items": [
            {
                "id": coach.id,
                "name": coach.name,
                "role": coach.role,
                "category": coach.source_category,
                "categories": coach.source_categories or [],
                "profile_url": coach.profile_url,
                "image_url": coach.image_url,
                "source": coach.source_name,
                "source_url": coach.source_url,
            }
            for coach in coaches
        ],
        "total": total,
        "page": page,
        "page_size": page_size,
        "categories": categories,
    }
