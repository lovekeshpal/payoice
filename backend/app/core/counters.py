from typing import Literal

from sqlalchemy import BigInteger, ForeignKey, String, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base

CounterKind = Literal["invoice", "receipt"]

_PREFIXES: dict[CounterKind, str] = {
    "invoice": "INV",
    "receipt": "RCPT",
}


class BusinessCounter(Base):
    """Per-business sequential counter for invoice and receipt numbers."""

    __tablename__ = "business_counters"

    business_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("businesses.id", ondelete="CASCADE"),
        primary_key=True,
    )
    kind: Mapped[str] = mapped_column(String(20), primary_key=True)
    next_value: Mapped[int] = mapped_column(BigInteger, nullable=False, default=1)


async def allocate_next_number(
    session: AsyncSession,
    business_id: int,
    kind: CounterKind,
) -> str:
    """Allocate the next sequential number (e.g. INV-0001) using SELECT ... FOR UPDATE."""
    await session.execute(
        pg_insert(BusinessCounter)
        .values(business_id=business_id, kind=kind, next_value=1)
        .on_conflict_do_nothing(index_elements=["business_id", "kind"])
    )

    counter = await session.scalar(
        select(BusinessCounter)
        .where(
            BusinessCounter.business_id == business_id,
            BusinessCounter.kind == kind,
        )
        .with_for_update()
    )
    if counter is None:
        raise RuntimeError(f"Counter row missing for business_id={business_id}, kind={kind}")

    allocated = counter.next_value
    counter.next_value = allocated + 1
    await session.flush()

    prefix = _PREFIXES[kind]
    return f"{prefix}-{allocated:04d}"
