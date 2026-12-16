from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.core.share import ShareLinkRead
from app.modules.auth.dependencies import CurrentUser
from app.modules.payments import service
from app.modules.payments.schemas import PaymentCreate, PaymentRead

router = APIRouter(tags=["payments"])

SessionDep = Annotated[AsyncSession, Depends(get_session)]


@router.post("/invoices/{invoice_id}/payments", status_code=status.HTTP_201_CREATED)
async def record_payment(
    invoice_id: int,
    payload: PaymentCreate,
    current_user: CurrentUser,
    session: SessionDep,
) -> PaymentRead:
    try:
        payment = await service.record_payment(
            session,
            current_user.business_id,
            invoice_id,
            payload,
        )
    except service.InvoiceNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Invoice not found",
        ) from exc
    except service.PaymentValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc

    return PaymentRead.model_validate(payment)


@router.get("/payments")
async def list_payments(
    current_user: CurrentUser,
    session: SessionDep,
    client_id: int | None = None,
    invoice_id: int | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[PaymentRead]:
    payments = await service.list_payments(
        session,
        current_user.business_id,
        client_id=client_id,
        invoice_id=invoice_id,
        limit=limit,
        offset=offset,
    )
    return [PaymentRead.model_validate(p) for p in payments]


@router.get("/payments/{payment_id}")
async def get_payment(
    payment_id: int,
    current_user: CurrentUser,
    session: SessionDep,
) -> PaymentRead:
    payment = await service.get_payment(session, current_user.business_id, payment_id)
    if payment is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Payment not found")
    return PaymentRead.model_validate(payment)


@router.delete("/payments/{payment_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_payment(
    payment_id: int,
    current_user: CurrentUser,
    session: SessionDep,
) -> Response:
    deleted = await service.delete_payment(session, current_user.business_id, payment_id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Payment not found")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/payments/{payment_id}/pdf")
async def get_payment_pdf(
    payment_id: int,
    current_user: CurrentUser,
    session: SessionDep,
) -> Response:
    result = await service.render_payment_pdf(session, current_user.business_id, payment_id)
    if result is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Payment not found")
    receipt_number, pdf_bytes = result
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{receipt_number}.pdf"'},
    )


@router.post("/payments/{payment_id}/share")
async def share_payment(
    payment_id: int,
    current_user: CurrentUser,
    session: SessionDep,
) -> ShareLinkRead:
    links = await service.create_or_get_payment_share_link(
        session,
        current_user.business_id,
        payment_id,
    )
    if links is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Payment not found")
    return links


@router.delete("/payments/{payment_id}/share", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_payment_share(
    payment_id: int,
    current_user: CurrentUser,
    session: SessionDep,
) -> Response:
    revoked = await service.revoke_payment_share_link(
        session,
        current_user.business_id,
        payment_id,
    )
    if not revoked:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Payment not found")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
