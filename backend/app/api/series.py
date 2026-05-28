# =============================================================================
# Series endpoints.
#
# create_series: ATOMIC batch insert. Pre-computes N timestamps from the
#   cadence + start_at, validates the whole batch against the 15-min rule,
#   then inserts the parent Series + N Posts in one transaction. If any slot
#   conflicts, the whole batch is rejected with a structured 409 and zero
#   rows land in the DB.
#
# list_series: just the user's series, newest first.
#
# delete_series: SELECTIVE cleanup. Published posts survive (they represent
#   emitted history); drafts/scheduled/failed posts are reaped. Three bulk
#   SQL statements, so O(1) round trips regardless of series size.
# =============================================================================
from datetime import datetime, timedelta, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user_id
from app.core.database import get_db
from app.core.scheduling import SpacingConflict, assert_spacing_ok
from app.models.post import Post, PostStatus
from app.models.series import Series
from app.schemas.series import SeriesCreate, SeriesCreateResponse, SeriesResponse

router = APIRouter(prefix="/series", tags=["series"])


def _compute_offsets(cadence: str, count: int) -> list[timedelta]:
    step = timedelta(days=1) if cadence == "daily" else timedelta(weeks=1)
    return [step * i for i in range(count)]


@router.post("", response_model=SeriesCreateResponse, status_code=status.HTTP_201_CREATED)
async def create_series(
    data: SeriesCreate,
    db: Annotated[AsyncSession, Depends(get_db)],
    user_id: Annotated[int, Depends(get_current_user_id)],
):
    now = datetime.now(timezone.utc)
    if data.start_at <= now:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="start_at must be in the future.",
        )

    # Spacing-check → inserts run in one transaction. SQLite serializes
    # writes at the file level, so under contention a concurrent series
    # create will fail loudly with "database is locked" rather than
    # silently overlap. Production on Postgres would use SELECT FOR UPDATE
    # on the spacing window or a per-(owner, platform) advisory lock.
    count = len(data.titles)
    offsets = _compute_offsets(data.cadence, count)
    candidates = [data.start_at + off for off in offsets]

    try:
        await assert_spacing_ok(
            db,
            owner_id=user_id,
            platform=data.platform,
            candidates=candidates,
        )
    except SpacingConflict as e:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "message": str(e),
                "conflict_at": e.conflict_at.isoformat(),
                "other_at": e.other_at.isoformat(),
            },
        )

    series = Series(
        name=data.name,
        platform=data.platform,
        cadence=data.cadence,
        start_at=data.start_at,
        count=count,
        owner_id=user_id,
    )
    db.add(series)
    await db.flush()  # series.id

    posts = [
        Post(
            title=data.titles[i],
            platform=data.platform,
            scheduled_at=candidates[i],
            status=PostStatus.SCHEDULED.value,
            owner_id=user_id,
            series_id=series.id,
            series_index=i,
        )
        for i in range(count)
    ]
    db.add_all(posts)
    await db.commit()

    for p in posts:
        await db.refresh(p)
    await db.refresh(series)

    return SeriesCreateResponse(series=SeriesResponse.model_validate(series), posts=posts)


@router.get("", response_model=list[SeriesResponse])
async def list_series(
    db: Annotated[AsyncSession, Depends(get_db)],
    user_id: Annotated[int, Depends(get_current_user_id)],
):
    q = (
        select(Series)
        .where(Series.owner_id == user_id)
        .order_by(Series.created_at.desc())
    )
    return list((await db.execute(q)).scalars().all())


@router.delete("/{series_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_series(
    series_id: int,
    db: Annotated[AsyncSession, Depends(get_db)],
    user_id: Annotated[int, Depends(get_current_user_id)],
):
    """Collapse a series. Published posts represent emitted state — they
    survive the grouping with their lineage cleared. Unpublished posts
    are scheduling intent and are reclaimed with the aggregate.

    Implemented as two bulk SQL statements + a row delete: O(1) round
    trips regardless of how many posts the series contains."""
    result = await db.execute(
        select(Series.id).where(Series.id == series_id, Series.owner_id == user_id)
    )
    if result.scalar_one_or_none() is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Series not found")

    emitted = Post.status == PostStatus.PUBLISHED.value

    # 1. Clear grouping from already-published posts (they survive deletion).
    await db.execute(
        update(Post)
        .where(Post.series_id == series_id, emitted)
        .values(series_id=None, series_index=None)
    )
    # 2. Delete unpublished posts in the series (drafts, scheduled, failed).
    await db.execute(
        delete(Post).where(Post.series_id == series_id, ~emitted)
    )
    # 3. Delete the Series row itself.
    await db.execute(delete(Series).where(Series.id == series_id))
    await db.commit()
