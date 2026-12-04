from sqlalchemy import Column, Integer, String, Text, JSON
from sqlalchemy.orm import declarative_base

Base = declarative_base()


class Coach(Base):
    __tablename__ = "coaches"

    id = Column(Integer, primary_key=True, index=True)
    record_key = Column(String(64), unique=True, nullable=False, index=True)

    name = Column(String(255), nullable=False, index=True)
    normalized_name = Column(String(255), nullable=False, index=True)
    role = Column(String(255))

    source_category = Column(String(150), nullable=False)
    source_categories = Column(JSON, nullable=False, default=list)

    profile_url = Column(Text)
    image_url = Column(Text)
    source_name = Column(String(255))
    source_url = Column(Text)
    directory_page = Column(Integer)

    raw_data = Column(JSON)
