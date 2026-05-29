# =============================================================================
# 15-minute same-platform spacing rule.
#
# This is the SINGLE source of truth for the constraint. Called from three
# places:
#   - POST /posts        (single post create)
#   - PATCH /posts/{id}  (reschedule or change platform)
#   - POST /series       (whole batch at once)
#
# Key behaviors:
#   - Strict "<" window. Exactly 15 min apart is OK. 14:59 is blocked.
#   - For batches, checks pairs INSIDE the batch + against existing DB rows
#     in one pass.
#   - SQL query is window-bounded so it stays fast on a big posts table.
#     Uses the composite (owner_id, platform, scheduled_at) index on Post.
#   - Per-owner. Your spacing rule doesn't see anyone else's calendar.
# =============================================================================
from datetime import datetime, timedelta, timezone
from typing import Iterable

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.post import Post

SPACING_WINDOW = timedelta(minutes=15)


class SpacingConflict(Exception):
    """Raised when a candidate scheduled_at violates the 15-minute spacing rule."""

    def __init__(self, message: str, conflict_at: datetime, other_at: datetime):
        super().__init__(message)
        self.conflict_at = conflict_at
        self.other_at = other_at


def _align_to_db_tz(dt: datetime) -> datetime:
    """Coerce an input datetime into the same representation we read back
    from the DB. SQLite's aiosqlite driver returns naive datetimes even
    when the column is DateTime(timezone=True), so comparing a tz-aware
    candidate against a naive row crashes with `can't compare offset-naive
    and offset-aware datetimes`. We project everything onto naive-UTC at
    the boundary so the arithmetic stays consistent.
    """
    if dt.tzinfo is None:
        return dt
    return dt.astimezone(timezone.utc).replace(tzinfo=None)


async def assert_spacing_ok(
    db: AsyncSession,
    *,
    owner_id: int,
    platform: str,
    candidates: list[datetime],
    ignore_existing_ids: Iterable[int] = (),
) -> None:
    """Enforce the 15-minute same-platform spacing rule.

    Strict `<` window: two posts exactly 15 minutes apart are allowed.
    Used by POST /posts, PATCH /posts/{id}, and POST /series.
    """
    if not candidates:
        return

    norm = [_align_to_db_tz(c) for c in candidates]

    # In-batch check. Only adjacent pairs in a sorted list can violate a
    # min-gap rule, so this is O(N) not O(N^2). Catches series like
    # [10:00, 10:05] where the two new posts collide with each other
    # before they even reach the database.
    sorted_norm = sorted(norm)
    for a, b in zip(sorted_norm, sorted_norm[1:]):
        if b - a < SPACING_WINDOW:
            raise SpacingConflict(
                f"Two new posts on {platform} are within 15 minutes of each other.",
                conflict_at=a,
                other_at=b,
            )

    # Window-bounded DB query. We only need posts within +/- 15 min of
    # any candidate. This is what the composite index supports: jump to
    # owner+platform, then range-scan a tiny slice of scheduled_at.
    lo = min(norm) - SPACING_WINDOW
    hi = max(norm) + SPACING_WINDOW

    q = select(Post.id, Post.scheduled_at).where(
        Post.owner_id == owner_id,
        Post.platform == platform,
        Post.scheduled_at.is_not(None),
        Post.scheduled_at >= lo,
        Post.scheduled_at <= hi,
    )
    # ignore_existing_ids = self-exclusion for PATCH /posts/{id}: when you
    # save a post without moving it, we don't want it to collide with itself.
    ignore = set(ignore_existing_ids)
    if ignore:
        q = q.where(Post.id.notin_(ignore))

    existing = (await db.execute(q)).all()

    for c in norm:
        for _eid, e_at in existing:
            e_at_n = _align_to_db_tz(e_at)
            if abs((c - e_at_n).total_seconds()) < SPACING_WINDOW.total_seconds():
                raise SpacingConflict(
                    f"A post on {platform} is already scheduled within 15 minutes of {c.isoformat()}.",
                    conflict_at=c,
                    other_at=e_at_n,
                )
