from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.modules.auth.dependencies import CurrentUser
from app.modules.ledger import service
from app.modules.ledger.schemas import BusinessSummaryRead, ClientLedgerRead

router = APIRouter(tags=["ledger"])

SessionDep = Annotated[AsyncSession, Depends(get_session)]


@router.get("/clients/{client_id}/ledger")
async def get_client_ledger(
    client_id: int,
    current_user: CurrentUser,
    session: SessionDep,
) -> ClientLedgerRead:
    ledger = await service.get_client_ledger(session, current_user.business_id, client_id)
    if ledger is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Client not found")
    return ledger


@router.get("/summary")
async def get_summary(
    current_user: CurrentUser,
    session: SessionDep,
) -> BusinessSummaryRead:
    return await service.get_business_summary(session, current_user.business_id)
