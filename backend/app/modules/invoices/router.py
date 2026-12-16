from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.modules.auth.dependencies import CurrentUser
from app.modules.invoices import service
from app.modules.invoices.schemas import (
    InvoiceCreate,
    InvoiceDetailRead,
    InvoiceRead,
    InvoiceStatus,
    InvoiceUpdate,
)

router = APIRouter(prefix="/invoices", tags=["invoices"])

SessionDep = Annotated[AsyncSession, Depends(get_session)]


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_invoice(
    payload: InvoiceCreate,
    current_user: CurrentUser,
    session: SessionDep,
) -> InvoiceDetailRead:
    try:
        return await service.create_invoice(session, current_user.business_id, payload)
    except service.ClientNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Client not found",
        ) from exc


@router.get("")
async def list_invoices(
    current_user: CurrentUser,
    session: SessionDep,
    client_id: int | None = None,
    invoice_status: Annotated[InvoiceStatus | None, Query(alias="status")] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[InvoiceRead]:
    invoices = await service.list_invoices(
        session,
        current_user.business_id,
        client_id=client_id,
        status=invoice_status,
        limit=limit,
        offset=offset,
    )
    return [InvoiceRead.model_validate(inv) for inv in invoices]


@router.get("/{invoice_id}")
async def get_invoice(
    invoice_id: int,
    current_user: CurrentUser,
    session: SessionDep,
) -> InvoiceDetailRead:
    invoice = await service.get_invoice_detail(session, current_user.business_id, invoice_id)
    if invoice is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invoice not found")
    return invoice


@router.patch("/{invoice_id}")
async def update_invoice(
    invoice_id: int,
    payload: InvoiceUpdate,
    current_user: CurrentUser,
    session: SessionDep,
) -> InvoiceDetailRead:
    try:
        invoice = await service.update_invoice(
            session,
            current_user.business_id,
            invoice_id,
            payload,
        )
    except service.InvoiceLockedError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc

    if invoice is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invoice not found")
    return invoice


@router.post("/{invoice_id}/void")
async def void_invoice(
    invoice_id: int,
    current_user: CurrentUser,
    session: SessionDep,
) -> InvoiceDetailRead:
    try:
        invoice = await service.void_invoice(session, current_user.business_id, invoice_id)
    except service.InvoiceLockedError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc

    if invoice is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invoice not found")
    return invoice
