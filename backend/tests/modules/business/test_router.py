from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.auth.models import User
from app.modules.auth.security import create_access_token, hash_password


async def test_business_profile_requires_auth(client: AsyncClient) -> None:
    assert (await client.get("/business")).status_code == 401
    assert (await client.patch("/business", json={"name": "X"})).status_code == 401


async def test_business_get_and_patch_with_gstin_validation(client: AsyncClient) -> None:
    signup_res = await client.post(
        "/auth/signup",
        json={
            "business_name": "Studio Alpha",
            "full_name": "Aarav",
            "email": "biz@example.com",
            "password": "password123",
        },
    )
    headers = {"Authorization": f"Bearer {signup_res.json()['access_token']}"}

    get_res = await client.get("/business", headers=headers)
    assert get_res.status_code == 200
    assert get_res.json()["name"] == "Studio Alpha"
    assert get_res.json()["gstin"] is None

    bad_gstin = await client.patch(
        "/business",
        json={"gstin": "INVALID123"},
        headers=headers,
    )
    assert bad_gstin.status_code == 422

    bad_upi = await client.patch(
        "/business",
        json={"upi_id": "not-a-upi"},
        headers=headers,
    )
    assert bad_upi.status_code == 422

    updated = await client.patch(
        "/business",
        json={
            "address": "12 MG Road, Bengaluru",
            "phone": "9876543210",
            "email": "billing@studioalpha.in",
            "gstin": "29abcde1234f1z5",
            "upi_id": "studioalpha@okaxis",
        },
        headers=headers,
    )
    assert updated.status_code == 200
    data = updated.json()
    assert data["address"] == "12 MG Road, Bengaluru"
    assert data["gstin"] == "29ABCDE1234F1Z5"
    assert data["upi_id"] == "studioalpha@okaxis"


async def test_business_patch_requires_owner_role(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    await client.post(
        "/auth/signup",
        json={
            "business_name": "Role Biz",
            "full_name": "Owner",
            "email": "owner@example.com",
            "password": "password123",
        },
    )
    owner = await db_session.scalar(select(User).where(User.email == "owner@example.com"))
    assert owner is not None

    staff = User(
        business_id=owner.business_id,
        email="staff@example.com",
        password_hash=hash_password("password123"),
        full_name="Staff Member",
        role="staff",
    )
    db_session.add(staff)
    await db_session.flush()

    staff_token = create_access_token(staff.id, staff.business_id)
    res = await client.patch(
        "/business",
        json={"name": "Hijacked"},
        headers={"Authorization": f"Bearer {staff_token}"},
    )
    assert res.status_code == 403
