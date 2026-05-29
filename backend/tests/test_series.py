from datetime import datetime, timedelta, timezone

import pytest
from httpx import AsyncClient


def future(hours: int = 1) -> datetime:
    return datetime.now(timezone.utc) + timedelta(hours=hours)


@pytest.mark.asyncio
async def test_series_create_generates_n_posts(client: AsyncClient, auth_headers: dict):
    start = future(2)
    r = await client.post(
        "/api/series",
        headers=auth_headers,
        json={
            "name": "Onboarding Drip",
            "platform": "instagram",
            "cadence": "daily",
            "start_at": start.isoformat(),
            "titles": ["Teaser", "Reveal", "Follow-up"],
        },
    )
    assert r.status_code == 201
    body = r.json()
    assert body["series"]["count"] == 3
    assert len(body["posts"]) == 3
    assert [p["series_index"] for p in body["posts"]] == [0, 1, 2]
    assert [p["title"] for p in body["posts"]] == ["Teaser", "Reveal", "Follow-up"]
    assert all(p["series_id"] == body["series"]["id"] for p in body["posts"])

    list_r = await client.get("/api/posts", headers=auth_headers)
    assert len(list_r.json()) == 3


@pytest.mark.asyncio
async def test_series_create_409_rolls_back_all(client: AsyncClient, auth_headers: dict):
    base = future(2)
    blocking = await client.post(
        "/api/posts",
        headers=auth_headers,
        json={
            "title": "in the way",
            "platform": "instagram",
            "scheduled_at": (base + timedelta(days=1, minutes=5)).isoformat(),
            "status": "scheduled",
        },
    )
    assert blocking.status_code == 201

    r = await client.post(
        "/api/series",
        headers=auth_headers,
        json={
            "name": "Doomed",
            "platform": "instagram",
            "cadence": "daily",
            "start_at": base.isoformat(),
            "titles": ["a", "b", "c"],
        },
    )
    assert r.status_code == 409

    list_r = await client.get("/api/posts", headers=auth_headers)
    assert len(list_r.json()) == 1


@pytest.mark.asyncio
async def test_series_rejects_past_start_at(client: AsyncClient, auth_headers: dict):
    r = await client.post(
        "/api/series",
        headers=auth_headers,
        json={
            "name": "Backdated",
            "platform": "youtube",
            "cadence": "weekly",
            "start_at": (datetime.now(timezone.utc) - timedelta(days=1)).isoformat(),
            "titles": ["a", "b"],
        },
    )
    assert r.status_code == 400


@pytest.mark.asyncio
async def test_series_rejects_empty_titles(client: AsyncClient, auth_headers: dict):
    r = await client.post(
        "/api/series",
        headers=auth_headers,
        json={
            "name": "No titles",
            "platform": "youtube",
            "cadence": "weekly",
            "start_at": future(24).isoformat(),
            "titles": [],
        },
    )
    assert r.status_code == 422


@pytest.mark.asyncio
async def test_series_delete_keeps_published_reaps_unpublished(
    client: AsyncClient, auth_headers: dict
):
    """Published posts represent emitted state and survive series deletion
    with their lineage cleared. Unpublished posts are scheduling intent
    and are removed with the aggregate."""
    r = await client.post(
        "/api/series",
        headers=auth_headers,
        json={
            "name": "Mixed-state series",
            "platform": "twitter",
            "cadence": "weekly",
            "start_at": future(2).isoformat(),
            "titles": ["one", "two", "three"],
        },
    )
    body = r.json()
    series_id = body["series"]["id"]
    posts = body["posts"]
    assert len(posts) == 3

    # Mark the middle post as already emitted.
    published_id = posts[1]["id"]
    patch = await client.patch(
        f"/api/posts/{published_id}",
        headers=auth_headers,
        json={"status": "published"},
    )
    assert patch.status_code == 200

    d = await client.delete(f"/api/series/{series_id}", headers=auth_headers)
    assert d.status_code == 204

    listing = await client.get("/api/series", headers=auth_headers)
    assert listing.json() == []

    remaining = await client.get("/api/posts", headers=auth_headers)
    rows = remaining.json()
    assert len(rows) == 1, "only the published post should survive"
    survivor = rows[0]
    assert survivor["id"] == published_id
    assert survivor["status"] == "published"
    assert survivor["series_id"] is None
    assert survivor["series_index"] is None


@pytest.mark.asyncio
async def test_series_delete_404_when_already_deleted(client: AsyncClient, auth_headers: dict):
    r = await client.post(
        "/api/series",
        headers=auth_headers,
        json={
            "name": "Twice deleted",
            "platform": "tiktok",
            "cadence": "daily",
            "start_at": future(2).isoformat(),
            "titles": ["a", "b"],
        },
    )
    series_id = r.json()["series"]["id"]

    first = await client.delete(f"/api/series/{series_id}", headers=auth_headers)
    assert first.status_code == 204
    second = await client.delete(f"/api/series/{series_id}", headers=auth_headers)
    assert second.status_code == 404


