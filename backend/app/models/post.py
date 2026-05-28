from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, Index
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
import enum

from app.core.database import Base


class PostStatus(str, enum.Enum):
    DRAFT = "draft"
    SCHEDULED = "scheduled"
    PUBLISHED = "published"
    FAILED = "failed"


class Post(Base):
    __tablename__ = "posts"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(255), nullable=False)
    platform = Column(String(64), nullable=False)
    scheduled_at = Column(DateTime(timezone=True), nullable=True)
    status = Column(String(32), default=PostStatus.DRAFT.value, nullable=False)
    owner_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    # Nullable: a Post can exist outside a series. When part of a series,
    # series_index is the 0-based slot ("Teaser" = 0, "Reveal" = 1, etc).
    series_id = Column(Integer, ForeignKey("series.id"), nullable=True)
    series_index = Column(Integer, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    owner = relationship("User", back_populates="posts")
    series = relationship("Series", back_populates="posts")

    __table_args__ = (
        # Composite index supports the 15-min spacing query:
        # WHERE owner_id=? AND platform=? AND scheduled_at BETWEEN ? AND ?
        # Column order matters: most-selective filter first (owner), then
        # the next filter (platform), then the range column (scheduled_at).
        Index("ix_posts_owner_platform_time", "owner_id", "platform", "scheduled_at"),
        # Per-series slot uniqueness. SQL treats NULLs as distinct, so
        # non-series posts (series_id=NULL) coexist freely under this index.
        Index("uq_posts_series_slot", "series_id", "series_index", unique=True),
    )
