from sqlalchemy import (
    Column,
    Integer,
    String,
    Text,
    Date,
    ForeignKey,
    DateTime,
    UniqueConstraint,
)
from sqlalchemy.sql import func
from sqlalchemy.orm import relationship

from app.db.base import Base


class AthleteSeasonBest(Base):

    __tablename__ = "athlete_season_bests"

    __table_args__ = (
        UniqueConstraint(
            "athlete_id",
            "season_year",
            "event",
            name="uq_athlete_season_event",
        ),
    )

    id = Column(Integer, primary_key=True, index=True)

    athlete_id = Column(
        Integer,
        ForeignKey("athletes.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    season_year = Column(
        Integer,
        nullable=False,
    )

    event = Column(
        String(255),
        nullable=False,
    )

    mark = Column(
        String(100),
        nullable=True,
    )

    wind = Column(
        String(50),
        nullable=True,
    )

    result_date = Column(
        Date,
        nullable=True,
    )

    venue = Column(
        Text,
        nullable=True,
    )

    scraped_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
    )

    athlete = relationship(
        "Athlete",
        back_populates="season_bests",
    )