from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.auth.models import Business
from app.modules.business.schemas import BusinessUpdate


async def get_business(session: AsyncSession, business_id: int) -> Business | None:
    """Fetch a business by primary key."""
    return await session.get(Business, business_id)


async def update_business(
    session: AsyncSession,
    business_id: int,
    payload: BusinessUpdate,
) -> Business | None:
    """Partially update a business profile."""
    business = await session.get(Business, business_id)
    if business is None:
        return None

    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(business, field, value)

    await session.commit()
    await session.refresh(business)
    return business
