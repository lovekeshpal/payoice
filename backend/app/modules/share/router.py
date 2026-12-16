from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.core.rate_limit import SlidingWindowRateLimiter
from app.modules.invoices import service as invoice_service
from app.modules.payments import service as payment_service

router = APIRouter(prefix="/s", tags=["share"])

SessionDep = Annotated[AsyncSession, Depends(get_session)]
public_share_rate_limiter = SlidingWindowRateLimiter(max_requests=30, window_seconds=60)


_SHARE_HEADERS = {
    "Cache-Control": "private, no-store",
    "X-Robots-Tag": "noindex, nofollow",
}


@router.get("/i/{token}", dependencies=[Depends(public_share_rate_limiter)])
async def get_shared_invoice_pdf(token: str, session: SessionDep) -> Response:
    result = await invoice_service.render_invoice_pdf_by_token(session, token)
    if result is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    number, pdf_bytes = result
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'inline; filename="{number}.pdf"',
            **_SHARE_HEADERS,
        },
    )


@router.get("/r/{token}", dependencies=[Depends(public_share_rate_limiter)])
async def get_shared_receipt_pdf(token: str, session: SessionDep) -> Response:
    result = await payment_service.render_payment_pdf_by_token(session, token)
    if result is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    receipt_number, pdf_bytes = result
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'inline; filename="{receipt_number}.pdf"',
            **_SHARE_HEADERS,
        },
    )
