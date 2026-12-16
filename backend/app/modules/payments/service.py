import secrets

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.counters import allocate_next_number
from app.core.pdf import render_pdf
from app.core.share import ShareLinkRead, build_share_links
from app.modules.auth.models import Business
from app.modules.clients.models import Client
from app.modules.invoices.models import Invoice
from app.modules.payments.models import Payment
from app.modules.payments.schemas import PaymentCreate


class InvoiceNotFoundError(Exception):
    """Raised when the target invoice does not exist in the business."""


class PaymentValidationError(Exception):
    """Raised when a payment violates business rules (void invoice or overpayment)."""


async def record_payment(
    session: AsyncSession,
    business_id: int,
    invoice_id: int,
    payload: PaymentCreate,
) -> Payment:
    """Record a payment against an invoice, locking the invoice row to prevent overpayment."""
    invoice = await session.scalar(
        select(Invoice)
        .where(Invoice.id == invoice_id, Invoice.business_id == business_id)
        .with_for_update()
    )
    if invoice is None:
        raise InvoiceNotFoundError

    if invoice.status == "void":
        raise PaymentValidationError("Cannot record payment on a void invoice")

    already_paid = await session.scalar(
        select(func.coalesce(func.sum(Payment.amount_paise), 0)).where(
            Payment.invoice_id == invoice.id,
            Payment.business_id == business_id,
        )
    )
    remaining = invoice.total_paise - int(already_paid or 0)
    if payload.amount_paise > remaining:
        raise PaymentValidationError("Payment amount exceeds invoice balance")

    receipt_number = await allocate_next_number(session, business_id, "receipt")
    payment = Payment(
        business_id=business_id,
        client_id=invoice.client_id,
        invoice_id=invoice.id,
        receipt_number=receipt_number,
        amount_paise=payload.amount_paise,
        paid_on=payload.paid_on,
        method=payload.method,
        reference=payload.reference,
    )
    session.add(payment)
    await session.commit()
    await session.refresh(payment)
    return payment


async def list_payments(
    session: AsyncSession,
    business_id: int,
    *,
    client_id: int | None = None,
    invoice_id: int | None = None,
    limit: int = 20,
    offset: int = 0,
) -> list[Payment]:
    """List payments for a business with optional client_id and invoice_id filters."""
    stmt = select(Payment).where(Payment.business_id == business_id).order_by(Payment.id)
    if client_id is not None:
        stmt = stmt.where(Payment.client_id == client_id)
    if invoice_id is not None:
        stmt = stmt.where(Payment.invoice_id == invoice_id)
    stmt = stmt.limit(limit).offset(offset)
    result = await session.scalars(stmt)
    return list(result.all())


async def get_payment(
    session: AsyncSession,
    business_id: int,
    payment_id: int,
) -> Payment | None:
    """Fetch a single payment belonging to the business, or None if missing."""
    return await session.scalar(
        select(Payment).where(Payment.id == payment_id, Payment.business_id == business_id)
    )


async def delete_payment(
    session: AsyncSession,
    business_id: int,
    payment_id: int,
) -> bool:
    """Delete a payment belonging to the business; return True if deleted."""
    payment = await get_payment(session, business_id, payment_id)
    if payment is None:
        return False

    await session.delete(payment)
    await session.commit()
    return True


async def _render_payment_pdf_bytes(
    session: AsyncSession,
    payment: Payment,
) -> tuple[str, bytes]:
    business = await session.get(Business, payment.business_id)
    client = await session.get(Client, payment.client_id)
    invoice = await session.get(Invoice, payment.invoice_id)
    if invoice is None:
        raise RuntimeError(f"Invoice {payment.invoice_id} missing for payment {payment.id}")

    total_paid = await session.scalar(
        select(func.coalesce(func.sum(Payment.amount_paise), 0)).where(
            Payment.invoice_id == invoice.id,
            Payment.business_id == payment.business_id,
        )
    )
    remaining_balance_paise = invoice.total_paise - int(total_paid or 0)
    pdf_bytes = await render_pdf(
        "receipt.html",
        {
            "business": business,
            "client": client,
            "invoice": invoice,
            "payment": payment,
            "remaining_balance_paise": remaining_balance_paise,
        },
    )
    return payment.receipt_number, pdf_bytes


async def render_payment_pdf(
    session: AsyncSession,
    business_id: int,
    payment_id: int,
) -> tuple[str, bytes] | None:
    """Render a receipt PDF for the authenticated business."""
    payment = await get_payment(session, business_id, payment_id)
    if payment is None:
        return None
    return await _render_payment_pdf_bytes(session, payment)


async def render_payment_pdf_by_token(
    session: AsyncSession,
    token: str,
) -> tuple[str, bytes] | None:
    """Render a receipt PDF by public share token."""
    payment = await session.scalar(select(Payment).where(Payment.share_token == token))
    if payment is None:
        return None
    return await _render_payment_pdf_bytes(session, payment)


async def create_or_get_payment_share_link(
    session: AsyncSession,
    business_id: int,
    payment_id: int,
) -> ShareLinkRead | None:
    """Generate (or reuse) a public share token and WhatsApp URL for a payment receipt."""
    payment = await get_payment(session, business_id, payment_id)
    if payment is None:
        return None

    if payment.share_token is None:
        payment.share_token = secrets.token_urlsafe(24)
        await session.commit()
        await session.refresh(payment)

    business = await session.get(Business, business_id)
    client = await session.get(Client, payment.client_id)
    if business is None or client is None:
        raise RuntimeError(f"Business {business_id} or client {payment.client_id} missing")

    return build_share_links(
        public_base_url=get_settings().public_base_url,
        path_prefix="/s/r",
        token=payment.share_token,
        client_phone=client.phone,
        business_name=business.name,
        doc_label="payment receipt",
        doc_number=payment.receipt_number,
        amount_paise=payment.amount_paise,
    )


async def revoke_payment_share_link(
    session: AsyncSession,
    business_id: int,
    payment_id: int,
) -> bool:
    """Revoke a payment receipt's public share token."""
    payment = await get_payment(session, business_id, payment_id)
    if payment is None:
        return False
    payment.share_token = None
    await session.commit()
    return True
