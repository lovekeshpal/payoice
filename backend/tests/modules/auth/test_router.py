import pytest
from httpx import AsyncClient
from pydantic import ValidationError

from app.core.config import Settings


async def test_signup_201_duplicate_409_and_weak_password_422(client: AsyncClient) -> None:
    payload = {
        "business_name": "Mehta Architects",
        "full_name": "Aarav Mehta",
        "email": "Aarav@Example.com",
        "password": "strongpassword123",
    }
    res = await client.post("/auth/signup", json=payload)
    assert res.status_code == 201
    data = res.json()
    assert "access_token" in data
    assert data["token_type"] == "bearer"
    assert "password_hash" not in data
    assert "refresh_token" in res.cookies

    dup = await client.post(
        "/auth/signup",
        json={**payload, "email": "aarav@example.com"},
    )
    assert dup.status_code == 409

    weak = await client.post(
        "/auth/signup",
        json={**payload, "email": "other@example.com", "password": "short"},
    )
    assert weak.status_code == 422


async def test_login_success_and_failures(client: AsyncClient) -> None:
    await client.post(
        "/auth/signup",
        json={
            "business_name": "Studio Nine",
            "full_name": "Neha Rao",
            "email": "neha@example.com",
            "password": "password123",
        },
    )

    ok = await client.post(
        "/auth/login",
        data={"username": "NEHA@example.com", "password": "password123"},
    )
    assert ok.status_code == 200
    body = ok.json()
    assert "access_token" in body
    assert body["token_type"] == "bearer"
    assert "password_hash" not in body
    assert "refresh_token" in ok.cookies

    wrong_pw = await client.post(
        "/auth/login",
        data={"username": "neha@example.com", "password": "wrongpassword"},
    )
    assert wrong_pw.status_code == 401

    unknown_email = await client.post(
        "/auth/login",
        data={"username": "nobody@example.com", "password": "password123"},
    )
    assert unknown_email.status_code == 401
    assert wrong_pw.json()["detail"] == unknown_email.json()["detail"]


async def test_me_with_and_without_token(client: AsyncClient) -> None:
    unauth = await client.get("/auth/me")
    assert unauth.status_code == 401

    signup_res = await client.post(
        "/auth/signup",
        json={
            "business_name": "Kiran Design",
            "full_name": "Kiran Joshi",
            "email": "kiran@example.com",
            "password": "password123",
        },
    )
    token = signup_res.json()["access_token"]

    me_res = await client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me_res.status_code == 200
    user = me_res.json()
    assert user["email"] == "kiran@example.com"
    assert user["full_name"] == "Kiran Joshi"
    assert user["role"] == "owner"
    assert "password_hash" not in user


async def test_refresh_rotates_and_rejects_old_token(client: AsyncClient) -> None:
    signup_res = await client.post(
        "/auth/signup",
        json={
            "business_name": "Rotate Co",
            "full_name": "Riya Sen",
            "email": "riya@example.com",
            "password": "password123",
        },
    )
    old_refresh = signup_res.cookies["refresh_token"]

    rotated_res = await client.post("/auth/refresh", cookies={"refresh_token": old_refresh})
    assert rotated_res.status_code == 200
    new_refresh = rotated_res.cookies["refresh_token"]
    assert new_refresh != old_refresh
    assert "access_token" in rotated_res.json()

    second_res = await client.post("/auth/refresh", cookies={"refresh_token": new_refresh})
    assert second_res.status_code == 200
    newest_refresh = second_res.cookies["refresh_token"]

    # Replaying an already-revoked token must fail AND revoke all active tokens for that user.
    replay_res = await client.post("/auth/refresh", cookies={"refresh_token": old_refresh})
    assert replay_res.status_code == 401

    newest_after_reuse = await client.post(
        "/auth/refresh",
        cookies={"refresh_token": newest_refresh},
    )
    assert newest_after_reuse.status_code == 401


async def test_logout_revokes_refresh_token(client: AsyncClient) -> None:
    signup_res = await client.post(
        "/auth/signup",
        json={
            "business_name": "Logout Co",
            "full_name": "Dev Patel",
            "email": "dev@example.com",
            "password": "password123",
        },
    )
    refresh_token = signup_res.cookies["refresh_token"]

    logout_res = await client.post("/auth/logout", cookies={"refresh_token": refresh_token})
    assert logout_res.status_code == 204

    after_logout = await client.post("/auth/refresh", cookies={"refresh_token": refresh_token})
    assert after_logout.status_code == 401


def test_short_jwt_secret_raises_validation_error() -> None:
    with pytest.raises(ValidationError, match="jwt_secret must be at least 32 characters"):
        Settings(
            database_url="postgresql+asyncpg://payoice:payoice@localhost:5433/payoice",
            jwt_secret="too-short",
            _env_file=None,
        )


async def test_auth_rate_limiting_returns_429(client: AsyncClient) -> None:
    for i in range(5):
        res = await client.post(
            "/auth/signup",
            json={
                "business_name": f"Rate Biz {i}",
                "full_name": "Rate User",
                "email": f"rate{i}@example.com",
                "password": "password123",
            },
        )
        assert res.status_code == 201

    sixth_signup = await client.post(
        "/auth/signup",
        json={
            "business_name": "Rate Biz 6",
            "full_name": "Rate User",
            "email": "rate6@example.com",
            "password": "password123",
        },
    )
    assert sixth_signup.status_code == 429

    for _ in range(5):
        login_res = await client.post(
            "/auth/login",
            data={"username": "rate0@example.com", "password": "wrongpassword"},
        )
        assert login_res.status_code == 401

    sixth_login = await client.post(
        "/auth/login",
        data={"username": "rate0@example.com", "password": "wrongpassword"},
    )
    assert sixth_login.status_code == 429
