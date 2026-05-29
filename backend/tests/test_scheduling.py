from datetime import datetime, timedelta, timezone

import pytest
from httpx import AsyncClient


def future(minutes: int = 60) -> str:
    return (datetime.now(timezone.utc) + timedelta(minutes=minutes)).isoformat()


def at(base: datetime, minutes: int) -> str:
    return (base + timedelta(minutes=minutes)).isoformat()


async def _register_second_user(client: AsyncClient) -> dict:
    await client.post(
        "/api/auth/register",
        json={"email": "other@example.com", "password": "otherpass123", "full_name": "Other"},
    )
    r = await client.post(
        "/api/auth/login",
        json={"email": "other@example.com", "password": "otherpass123"},
    )
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.mark.asyncio
async def test_spacing_allows_first_post(client: AsyncClient, auth_headers: dict):
    r = await client.post(
        "/api/posts",
        headers=auth_headers,
        json={"title": "first", "platform": "instagram", "scheduled_at": future(60), "status": "scheduled"},
    )
    assert r.status_code == 201


@pytest.mark.asyncio
async def test_spacing_blocks_within_15_minutes_same_platform(client: AsyncClient, auth_headers: dict):
    base = datetime.now(timezone.utc) + timedelta(hours=1)
    r1 = await client.post(
        "/api/posts",
        headers=auth_headers,
        json={"title": "a", "platform": "instagram", "scheduled_at": at(base, 0), "status": "scheduled"},
    )
    assert r1.status_code == 201

    r2 = await client.post(
        "/api/posts",
        headers=auth_headers,
        json={"title": "b", "platform": "instagram", "scheduled_at": at(base, 14), "status": "scheduled"},
    )
    assert r2.status_code == 409


@pytest.mark.asyncio
async def test_spacing_allows_exactly_15_minutes_apart(client: AsyncClient, auth_headers: dict):
    base = datetime.now(timezone.utc) + timedelta(hours=1)
    await client.post(
        "/api/posts",
        headers=auth_headers,
        json={"title": "a", "platform": "instagram", "scheduled_at": at(base, 0), "status": "scheduled"},
    )
    r = await client.post(
        "/api/posts",
        headers=auth_headers,
        json={"title": "b", "platform": "instagram", "scheduled_at": at(base, 15), "status": "scheduled"},
    )
    assert r.status_code == 201


@pytest.mark.asyncio
async def test_spacing_allows_different_platform(client: AsyncClient, auth_headers: dict):
    base = datetime.now(timezone.utc) + timedelta(hours=1)
    await client.post(
        "/api/posts",
        headers=auth_headers,
        json={"title": "a", "platform": "instagram", "scheduled_at": at(base, 0), "status": "scheduled"},
    )
    r = await client.post(
        "/api/posts",
        headers=auth_headers,
        json={"title": "b", "platform": "youtube", "scheduled_at": at(base, 5), "status": "scheduled"},
    )
    assert r.status_code == 201


@pytest.mark.asyncio
async def test_spacing_isolates_per_owner(client: AsyncClient, auth_headers: dict):
    base = datetime.now(timezone.utc) + timedelta(hours=1)
    await client.post(
        "/api/posts",
        headers=auth_headers,
        json={"title": "mine", "platform": "instagram", "scheduled_at": at(base, 0), "status": "scheduled"},
    )

    other = await _register_second_user(client)
    r = await client.post(
        "/api/posts",
        headers=other,
        json={"title": "theirs", "platform": "instagram", "scheduled_at": at(base, 5), "status": "scheduled"},
    )
    assert r.status_code == 201


@pytest.mark.asyncio
async def test_patch_allows_self_at_same_time(client: AsyncClient, auth_headers: dict):
    base = datetime.now(timezone.utc) + timedelta(hours=1)
    create = await client.post(
        "/api/posts",
        headers=auth_headers,
        json={"title": "self", "platform": "instagram", "scheduled_at": at(base, 0), "status": "scheduled"},
    )
    post_id = create.json()["id"]

    r = await client.patch(
        f"/api/posts/{post_id}",
        headers=auth_headers,
        json={"title": "renamed"},
    )
    assert r.status_code == 200

    r2 = await client.patch(
        f"/api/posts/{post_id}",
        headers=auth_headers,
        json={"scheduled_at": at(base, 30)},
    )
    assert r2.status_code == 200


@pytest.mark.asyncio
async def test_patch_blocks_collision_with_other(client: AsyncClient, auth_headers: dict):
    base = datetime.now(timezone.utc) + timedelta(hours=1)
    a = await client.post(
        "/api/posts",
        headers=auth_headers,
        json={"title": "a", "platform": "instagram", "scheduled_at": at(base, 0), "status": "scheduled"},
    )
    b = await client.post(
        "/api/posts",
        headers=auth_headers,
        json={"title": "b", "platform": "instagram", "scheduled_at": at(base, 60), "status": "scheduled"},
    )
    assert a.status_code == 201 and b.status_code == 201

    r = await client.patch(
        f"/api/posts/{b.json()['id']}",
        headers=auth_headers,
        json={"scheduled_at": at(base, 5)},
    )
    assert r.status_code == 409
