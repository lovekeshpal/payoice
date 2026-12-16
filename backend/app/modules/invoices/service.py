from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.counters import allocate_next_number
from app.core.money import compute_invoice_totals_paise, compute_line_total_paise
from app.modules.clients.models import Client
from app.modules.invoices.models import Invoice, InvoiceItem
from app.modules.invoices.schemas import (
    InvoiceCreate,
    InvoiceDetailRead,
    InvoiceItemCreate,
    InvoiceStatus,
    InvoiceUpdate,
    PaymentStatus,
)
from app.modules.payments.models import Payment


class ClientNotFoundError(Exception):
    """Raised when the referenced client does not exist in the business."""


class InvoiceLockedError(Exception):
    """Raised when an invoice cannot be modified or voided."""


def _compute_payment_status(total_paise: int, amount_paid_paise: int) -> PaymentStatus:
    if amount_paid_paise == 0 and total_paise > 0:
        return "unpaid"
    if amount_paid_paise >= total_paise:
        return "paid"
    return "partially_paid"


def _build_items(items_payload: list[InvoiceItemCreate]) -> tuple[list[InvoiceItem], list[int]]:
    items: list[InvoiceItem] = []
    line_totals: list[int] = []
    for item in items_payload:
        line_total = compute_line_total_paise(item.quantity, item.unit_price_paise)
        line_totals.append(line_total)
        items.append(
            InvoiceItem(
                description=item.description.strip(),
                quantity=item.quantity,
                unit_price_paise=item.unit_price_paise,
                line_total_paise=line_total,
            )
        )
    return items, line_totals


def _to_detail_read(invoice: Invoice, amount_paid_paise: int) -> InvoiceDetailRead:
    balance_paise = invoice.total_paise - amount_paid_paise
    return InvoiceDetailRead(
        id=invoice.id,
        business_id=invoice.business_id,
        client_id=invoice.client_id,
        number=invoice.number,
        issue_date=invoice.issue_date,
        due_date=invoice.due_date,
        notes=invoice.notes,
        tax_rate_bps=invoice.tax_rate_bps,
        subtotal_paise=invoice.subtotal_paise,
        tax_paise=invoice.tax_paise,
        total_paise=invoice.total_paise,
        status=invoice.status,  # type: ignore[arg-type]
        created_at=invoice.created_at,
        updated_at=invoice.updated_at,
        items=invoice.items,  # type: ignore[arg-type]
        amount_paid_paise=amount_paid_paise,
        balance_paise=balance_paise,
        payment_status=_compute_payment_status(invoice.total_paise, amount_paid_paise),
    )


async def _get_invoice_with_items(
    session: AsyncSession,
    business_id: int,
    invoice_id: int,
) -> Invoice | None:
    return await session.scalar(
        select(Invoice)
        .options(selectinload(Invoice.items))
        .where(Invoice.id == invoice_id, Invoice.business_id == business_id)
    )


async def _invoice_has_payments(session: AsyncSession, invoice_id: int) -> bool:
    payment_id = await session.scalar(
        select(Payment.id).where(Payment.invoice_id == invoice_id).limit(1)
    )
    return payment_id is not None


async def create_invoice(
    session: AsyncSession,
    business_id: int,
    payload: InvoiceCreate,
) -> InvoiceDetailRead:
    """Create a numbered invoice for a client in the business, computing totals server-side."""
    client_exists = await session.scalar(
        select(Client.id).where(
            Client.id == payload.client_id,
            Client.business_id == business_id,
        )
    )
    if client_exists is None:
        raise ClientNotFoundError

    items, line_totals = _build_items(payload.items)
    subtotal_paise, tax_paise, total_paise = compute_invoice_totals_paise(
        line_totals,
        payload.tax_rate_bps,
    )
    number = await allocate_next_number(session, business_id, "invoice")

    invoice = Invoice(
        business_id=business_id,
        client_id=payload.client_id,
        number=number,
        issue_date=payload.issue_date,
        due_date=payload.due_date,
        notes=payload.notes,
        tax_rate_bps=payload.tax_rate_bps,
        subtotal_paise=subtotal_paise,
        tax_paise=tax_paise,
        total_paise=total_paise,
        status="issued",
        items=items,
    )
    session.add(invoice)
    await session.commit()

    reloaded = await _get_invoice_with_items(session, business_id, invoice.id)
    assert reloaded is not None
    return _to_detail_read(reloaded, amount_paid_paise=0)


async def list_invoices(
    session: AsyncSession,
    business_id: int,
    *,
    client_id: int | None = None,
    status: InvoiceStatus | None = None,
    limit: int = 20,
    offset: int = 0,
) -> list[Invoice]:
    """List invoices for a business with optional client_id and status filters."""
    stmt = select(Invoice).where(Invoice.business_id == business_id).order_by(Invoice.id)
    if client_id is not None:
        stmt = stmt.where(Invoice.client_id == client_id)
    if status is not None:
        stmt = stmt.where(Invoice.status == status)
    stmt = stmt.limit(limit).offset(offset)
    result = await session.scalars(stmt)
    return list(result.all())


async def get_invoice_detail(
    session: AsyncSession,
    business_id: int,
    invoice_id: int,
) -> InvoiceDetailRead | None:
    """Fetch an invoice with its line items, amount paid, balance, and payment status."""
    invoice = await _get_invoice_with_items(session, business_id, invoice_id)
    if invoice is None:
        return None

    amount_paid = await session.scalar(
        select(func.coalesce(func.sum(Payment.amount_paise), 0)).where(
            Payment.invoice_id == invoice_id,
            Payment.business_id == business_id,
        )
    )
    return _to_detail_read(invoice, int(amount_paid or 0))


async def update_invoice(
    session: AsyncSession,
    business_id: int,
    invoice_id: int,
    payload: InvoiceUpdate,
) -> InvoiceDetailRead | None:
    """Update an invoice while it has no payments and is not void."""
    invoice = await _get_invoice_with_items(session, business_id, invoice_id)
    if invoice is None:
        return None

    if await _invoice_has_payments(session, invoice_id):
        raise InvoiceLockedError("Cannot edit an invoice that has payments")
    if invoice.status == "void":
        raise InvoiceLockedError("Cannot edit a void invoice")

    updates = payload.model_dump(exclude_unset=True)
    recompute_totals = False

    if "items" in updates:
        assert payload.items is not None
        new_items, line_totals = _build_items(payload.items)
        invoice.items = new_items
        recompute_totals = True
    else:
        line_totals = [item.line_total_paise for item in invoice.items]

    if "tax_rate_bps" in updates:
        invoice.tax_rate_bps = updates["tax_rate_bps"]
        recompute_totals = True

    if recompute_totals:
        subtotal, tax, total = compute_invoice_totals_paise(line_totals, invoice.tax_rate_bps)
        invoice.subtotal_paise = subtotal
        invoice.tax_paise = tax
        invoice.total_paise = total

    for field in ("issue_date", "due_date", "notes"):
        if field in updates:
            setattr(invoice, field, updates[field])

    await session.commit()
    reloaded = await _get_invoice_with_items(session, business_id, invoice.id)
    assert reloaded is not None
    return _to_detail_read(reloaded, amount_paid_paise=0)


async def void_invoice(
    session: AsyncSession,
    business_id: int,
    invoice_id: int,
) -> InvoiceDetailRead | None:
    """Void an invoice if it has no recorded payments."""
    invoice = await _get_invoice_with_items(session, business_id, invoice_id)
    if invoice is None:
        return None

    if await _invoice_has_payments(session, invoice_id):
        raise InvoiceLockedError("Cannot void an invoice that has payments")

    invoice.status = "void"
    await session.commit()
    reloaded = await _get_invoice_with_items(session, business_id, invoice.id)
    assert reloaded is not None
    return _to_detail_read(reloaded, amount_paid_paise=0)
