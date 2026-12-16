from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.modules.auth.models import Business, RefreshToken, User
from app.modules.auth.schemas import SignupRequest
from app.modules.auth.security import (
    create_access_token,
    generate_refresh_token,
    hash_password,
    hash_refresh_token,
    verify_password,
)


class EmailAlreadyExistsError(Exception):
    """Raised when attempting to register with an email already in use."""


async def _create_refresh_token_record(
    session: AsyncSession,
    user_id: int,
) -> str:
    """Persist a new hashed refresh token and return the raw opaque token."""
    settings = get_settings()
    raw_token = generate_refresh_token()
    expires_at = datetime.now(UTC) + timedelta(days=settings.refresh_token_days)
    session.add(
        RefreshToken(
            user_id=user_id,
            token_hash=hash_refresh_token(raw_token),
            expires_at=expires_at,
        )
    )
    return raw_token


async def signup(
    session: AsyncSession,
    payload: SignupRequest,
) -> tuple[User, str, str]:
    """Create a business and owner user, returning (user, access_token, refresh_token)."""
    normalized_email = payload.email.strip().lower()
    existing = await session.scalar(select(User).where(User.email == normalized_email))
    if existing is not None:
        raise EmailAlreadyExistsError

    business = Business(name=payload.business_name.strip())
    session.add(business)
    await session.flush()

    user = User(
        business_id=business.id,
        email=normalized_email,
        password_hash=hash_password(payload.password),
        full_name=payload.full_name.strip(),
        role="owner",
    )
    session.add(user)
    await session.flush()

    access_token = create_access_token(user.id, user.business_id)
    raw_refresh = await _create_refresh_token_record(session, user.id)
    await session.commit()
    await session.refresh(user)
    return user, access_token, raw_refresh


async def authenticate_user(
    session: AsyncSession,
    email: str,
    password: str,
) -> User | None:
    """Validate credentials and return the user, or None on failure."""
    normalized_email = email.strip().lower()
    user = await session.scalar(select(User).where(User.email == normalized_email))
    if user is None or not verify_password(password, user.password_hash):
        return None
    return user


async def issue_tokens_for_user(
    session: AsyncSession,
    user: User,
) -> tuple[str, str]:
    """Issue a new access token and persisted refresh token for a user."""
    access_token = create_access_token(user.id, user.business_id)
    raw_refresh = await _create_refresh_token_record(session, user.id)
    await session.commit()
    return access_token, raw_refresh


async def rotate_refresh_token(
    session: AsyncSession,
    raw_token: str,
) -> tuple[str, str] | None:
    """Validate and rotate a refresh token; return None if invalid, revoked, or expired."""
    token_hash = hash_refresh_token(raw_token)
    token_row = await session.scalar(
        select(RefreshToken).where(RefreshToken.token_hash == token_hash)
    )
    now = datetime.now(UTC)
    if (
        token_row is None
        or token_row.revoked_at is not None
        or token_row.expires_at <= now
    ):
        return None

    user = await session.get(User, token_row.user_id)
    if user is None:
        return None

    token_row.revoked_at = now
    access_token = create_access_token(user.id, user.business_id)
    new_raw_refresh = await _create_refresh_token_record(session, user.id)
    await session.commit()
    return access_token, new_raw_refresh


async def revoke_refresh_token(session: AsyncSession, raw_token: str) -> None:
    """Revoke an active refresh token if present."""
    token_hash = hash_refresh_token(raw_token)
    token_row = await session.scalar(
        select(RefreshToken).where(
            RefreshToken.token_hash == token_hash,
            RefreshToken.revoked_at.is_(None),
        )
    )
    if token_row is not None:
        token_row.revoked_at = datetime.now(UTC)
        await session.commit()
