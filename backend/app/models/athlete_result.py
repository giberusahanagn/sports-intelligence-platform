from sqlalchemy import (
    Column,
    Integer,
    String,
    Text,
    Date,
    ForeignKey,
    DateTime,
)
from sqlalchemy.sql import func
from sqlalchemy.orm import relationship

from app.db.base import Base


class AthleteResult(Base):

    __tablename__ = "athlete_results"

    id = Column(Integer, primary_key=True, index=True)

    athlete_id = Column(
        Integer,
        ForeignKey("athletes.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    competition_name = Column(
        String(500),
        nullable=True,
    )

    event = Column(
        String(255),
        nullable=True,
    )

    round = Column(
        String(100),
        nullable=True,
    )

    finish_position = Column(
        String(50),
        nullable=True,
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

    source_url = Column(
        Text,
        nullable=True,
    )

    scraped_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
    )

    athlete = relationship(
        "Athlete",
        back_populates="results",
    )