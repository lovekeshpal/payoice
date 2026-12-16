from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.modules.auth.dependencies import CurrentUser
from app.modules.business import service
from app.modules.business.schemas import BusinessRead, BusinessUpdate

router = APIRouter(prefix="/business", tags=["business"])

SessionDep = Annotated[AsyncSession, Depends(get_session)]


@router.get("")
async def get_business(current_user: CurrentUser, session: SessionDep) -> BusinessRead:
    business = await service.get_business(session, current_user.business_id)
    if business is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Business not found")
    return BusinessRead.model_validate(business)


@router.patch("")
async def update_business(
    payload: BusinessUpdate,
    current_user: CurrentUser,
    session: SessionDep,
) -> BusinessRead:
    if current_user.role != "owner":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the business owner can update the business profile",
        )

    business = await service.update_business(session, current_user.business_id, payload)
    if business is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Business not found")
    return BusinessRead.model_validate(business)
