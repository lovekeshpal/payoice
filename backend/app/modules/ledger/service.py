from datetime import date, datetime
from zoneinfo import ZoneInfo

from sqlalchemy import BigInteger, func, literal, select, union_all
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.modules.clients.models import Client
from app.modules.invoices.models import Invoice
from app.modules.ledger.schemas import (
    BusinessSummaryRead,
    ClientLedgerRead,
    LedgerEntryRead,
    TopClientBalanceRead,
)
from app.modules.payments.models import Payment


async def get_client_ledger(
    session: AsyncSession,
    business_id: int,
    client_id: int,
) -> ClientLedgerRead | None:
    """Compute chronological ledger entries and SQL-aggregated totals for a client."""
    client = await session.scalar(
        select(Client).where(Client.id == client_id, Client.business_id == business_id)
    )
    if client is None:
        return None

    inv_entries = select(
        literal("invoice").label("kind"),
        Invoice.id.label("entry_id"),
        Invoice.issue_date.label("entry_date"),
        Invoice.number.label("reference"),
        Invoice.total_paise.label("debit_paise"),
        literal(0, type_=BigInteger).label("credit_paise"),
        literal(0).label("sort_order"),
    ).where(
        Invoice.business_id == business_id,
        Invoice.client_id == client_id,
        Invoice.status != "void",
    )

    pay_entries = select(
        literal("payment").label("kind"),
        Payment.id.label("entry_id"),
        Payment.paid_on.label("entry_date"),
        Payment.receipt_number.label("reference"),
        literal(0, type_=BigInteger).label("debit_paise"),
        Payment.amount_paise.label("credit_paise"),
        literal(1).label("sort_order"),
    ).where(
        Payment.business_id == business_id,
        Payment.client_id == client_id,
    )

    combined = union_all(inv_entries, pay_entries).subquery("ledger_entries")
    running_balance = func.sum(combined.c.debit_paise - combined.c.credit_paise).over(
        order_by=[combined.c.entry_date, combined.c.sort_order, combined.c.entry_id]
    )

    entries_stmt = select(
        combined.c.kind,
        combined.c.entry_id,
        combined.c.entry_date,
        combined.c.reference,
        combined.c.debit_paise,
        combined.c.credit_paise,
        running_balance.label("running_balance_paise"),
    ).order_by(combined.c.entry_date, combined.c.sort_order, combined.c.entry_id)

    rows = (await session.execute(entries_stmt)).all()
    entries = [
        LedgerEntryRead(
            kind=row.kind,
            entry_id=row.entry_id,
            date=row.entry_date,
            reference=row.reference,
            debit_paise=int(row.debit_paise),
            credit_paise=int(row.credit_paise),
            running_balance_paise=int(row.running_balance_paise),
        )
        for row in rows
    ]

    totals_row = (
        await session.execute(
            select(
                func.coalesce(func.sum(combined.c.debit_paise), 0).label("billed_paise"),
                func.coalesce(func.sum(combined.c.credit_paise), 0).label("paid_paise"),
            )
        )
    ).one()

    billed_paise = int(totals_row.billed_paise)
    paid_paise = int(totals_row.paid_paise)

    return ClientLedgerRead(
        client_id=client.id,
        client_name=client.name,
        billed_paise=billed_paise,
        paid_paise=paid_paise,
        outstanding_paise=billed_paise - paid_paise,
        entries=entries,
    )


async def get_business_summary(
    session: AsyncSession,
    business_id: int,
    *,
    as_of: date | None = None,
    now_utc: datetime | None = None,
) -> BusinessSummaryRead:
    """Compute business-wide receivables and monthly collections using SQL aggregates."""
    tz = ZoneInfo(get_settings().business_timezone)
    if as_of is not None:
        today = as_of
    elif now_utc is not None:
        today = now_utc.astimezone(tz).date()
    else:
        today = datetime.now(tz).date()
    month_start = today.replace(day=1)
    if today.month == 12:
        next_month_start = date(today.year + 1, 1, 1)
    else:
        next_month_start = date(today.year, today.month + 1, 1)

    billed_subq = (
        select(
            Invoice.client_id.label("client_id"),
            func.coalesce(func.sum(Invoice.total_paise), 0).label("billed_paise"),
        )
        .where(Invoice.business_id == business_id, Invoice.status != "void")
        .group_by(Invoice.client_id)
        .subquery("billed")
    )
    paid_subq = (
        select(
            Payment.client_id.label("client_id"),
            func.coalesce(func.sum(Payment.amount_paise), 0).label("paid_paise"),
        )
        .where(Payment.business_id == business_id)
        .group_by(Payment.client_id)
        .subquery("paid")
    )
    outstanding_expr = (
        func.coalesce(billed_subq.c.billed_paise, 0) - func.coalesce(paid_subq.c.paid_paise, 0)
    )
    client_balances = (
        select(
            Client.id.label("client_id"),
            Client.name.label("client_name"),
            func.coalesce(billed_subq.c.billed_paise, 0).label("billed_paise"),
            func.coalesce(paid_subq.c.paid_paise, 0).label("paid_paise"),
            outstanding_expr.label("outstanding_paise"),
        )
        .select_from(Client)
        .outerjoin(billed_subq, billed_subq.c.client_id == Client.id)
        .outerjoin(paid_subq, paid_subq.c.client_id == Client.id)
        .where(Client.business_id == business_id)
        .subquery("client_balances")
    )

    agg_row = (
        await session.execute(
            select(
                func.coalesce(func.sum(client_balances.c.outstanding_paise), 0).label(
                    "total_outstanding_paise"
                ),
                func.count()
                .filter(client_balances.c.outstanding_paise > 0)
                .label("clients_with_balance_count"),
            )
        )
    ).one()

    collected_this_month = await session.scalar(
        select(func.coalesce(func.sum(Payment.amount_paise), 0)).where(
            Payment.business_id == business_id,
            Payment.paid_on >= month_start,
            Payment.paid_on < next_month_start,
        )
    )

    top_rows = (
        await session.execute(
            select(client_balances)
            .where(client_balances.c.outstanding_paise > 0)
            .order_by(
                client_balances.c.outstanding_paise.desc(),
                client_balances.c.client_id.asc(),
            )
            .limit(5)
        )
    ).all()

    return BusinessSummaryRead(
        total_outstanding_paise=int(agg_row.total_outstanding_paise),
        collected_this_month_paise=int(collected_this_month or 0),
        clients_with_balance_count=int(agg_row.clients_with_balance_count),
        top_clients=[
            TopClientBalanceRead(
                client_id=row.client_id,
                client_name=row.client_name,
                billed_paise=int(row.billed_paise),
                paid_paise=int(row.paid_paise),
                outstanding_paise=int(row.outstanding_paise),
            )
            for row in top_rows
        ],
    )
