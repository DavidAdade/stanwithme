# =============================================================================
# Series request/response schemas.
#
# Two important shape choices:
#   1. count is NOT in the request. It's derived from len(titles) server-side.
#      One source of truth. The client can't send count=5 with 3 titles.
#   2. start_at gets normalized to aware UTC by a field validator. SQLite
#      hands back naive datetimes, and Python raises TypeError when you mix
#      naive and aware. Normalizing at the boundary keeps the rest of the
#      code simple.
# =============================================================================
from datetime import datetime, timezone
from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator

from app.schemas.post import PostResponse

MAX_SERIES_COUNT = 52  # one year of weekly posts
Cadence = Literal["daily", "weekly"]


class SeriesCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    platform: str = Field(min_length=1, max_length=64)
    cadence: Cadence
    start_at: datetime
    titles: list[str] = Field(min_length=1, max_length=MAX_SERIES_COUNT)

    @field_validator("start_at")
    @classmethod
    def normalize_to_utc(cls, v: datetime) -> datetime:
        # Naive datetimes (no offset in the ISO string) are treated as UTC so
        # downstream comparisons against tz-aware `now` don't TypeError.
        if v.tzinfo is None:
            return v.replace(tzinfo=timezone.utc)
        return v.astimezone(timezone.utc)

    @field_validator("titles")
    @classmethod
    def titles_non_empty(cls, v: list[str]) -> list[str]:
        if any(not t.strip() for t in v):
            raise ValueError("All titles must be non-empty.")
        return v


class SeriesResponse(BaseModel):
    id: int
    name: str
    platform: str
    cadence: str
    start_at: datetime
    count: int
    owner_id: int
    created_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class SeriesCreateResponse(BaseModel):
    series: SeriesResponse
    posts: list[PostResponse]
