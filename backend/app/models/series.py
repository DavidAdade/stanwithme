# =============================================================================
# Series model: the parent row for a content series.
# Each Series owns N Post rows (1:N relationship). Posts know their slot
# via Post.series_index. count is stored on the parent for fast reads (we
# don't have to COUNT(*) to render the badge "Teaser 1/3"), and it's derived
# from len(titles) at create time so client and server can't disagree.
# =============================================================================
from sqlalchemy import Column, Integer, String, DateTime, ForeignKey
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.core.database import Base


class Series(Base):
    __tablename__ = "series"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False)
    platform = Column(String(64), nullable=False)
    cadence = Column(String(16), nullable=False)  # "daily" | "weekly"
    start_at = Column(DateTime(timezone=True), nullable=False)
    count = Column(Integer, nullable=False)
    owner_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    posts = relationship("Post", back_populates="series")
