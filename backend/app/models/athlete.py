from sqlalchemy import (
    Column,
    Integer,
    String,
    Text,
    Date,
    DateTime,
)
from sqlalchemy.sql import func
from sqlalchemy.orm import relationship

from app.db.base import Base


class Athlete(Base):

    __tablename__ = "athletes"

    id = Column(Integer, primary_key=True, index=True)

    # Official Athletics Federation of India athlete ID
    afi_athlete_id = Column(
        String(50),
        unique=True,
        nullable=True,
    )

    name = Column(String(255), nullable=False)

    date_of_birth = Column(Date, nullable=True)

    location = Column(String(255), nullable=True)

    category = Column(String(100), nullable=True)

    age = Column(Integer, nullable=True)

    event = Column(String(255), nullable=True)

    personal_best = Column(String(100), nullable=True)

    personal_best_date = Column(Date, nullable=True)

    personal_best_venue = Column(Text, nullable=True)

    profile_url = Column(
        Text,
        unique=True,
        nullable=False,
    )

    source = Column(
        String(100),
        default="AFI",
    )

    scraped_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
    )

    results = relationship(
        "AthleteResult",
        back_populates="athlete",
        cascade="all, delete-orphan",
    )

    season_bests = relationship(
        "AthleteSeasonBest",
        back_populates="athlete",
        cascade="all, delete-orphan",
    )