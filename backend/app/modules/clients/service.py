from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.clients.models import Client
from app.modules.clients.schemas import ClientCreate, ClientUpdate
from app.modules.invoices.models import Invoice


class ClientHasInvoicesError(Exception):
    """Raised when attempting to delete a client that has existing invoices."""


async def create_client(
    session: AsyncSession,
    business_id: int,
    payload: ClientCreate,
) -> Client:
    """Create and persist a new client scoped to the given business."""
    client = Client(business_id=business_id, **payload.model_dump())
    session.add(client)
    await session.commit()
    await session.refresh(client)
    return client


async def list_clients(
    session: AsyncSession,
    business_id: int,
    *,
    limit: int = 20,
    offset: int = 0,
    q: str | None = None,
) -> list[Client]:
    """List a business's clients with pagination and optional case-insensitive name search."""
    stmt = select(Client).where(Client.business_id == business_id).order_by(Client.id)
    if q:
        stmt = stmt.where(func.lower(Client.name).contains(q.lower(), autoescape=True))
    stmt = stmt.limit(limit).offset(offset)
    result = await session.scalars(stmt)
    return list(result.all())


async def get_client(
    session: AsyncSession,
    business_id: int,
    client_id: int,
) -> Client | None:
    """Fetch a single client belonging to the given business, or None if missing."""
    return await session.scalar(
        select(Client).where(Client.id == client_id, Client.business_id == business_id)
    )


async def update_client(
    session: AsyncSession,
    business_id: int,
    client_id: int,
    payload: ClientUpdate,
) -> Client | None:
    """Partially update a business's client, returning None if it does not exist."""
    client = await get_client(session, business_id, client_id)
    if client is None:
        return None

    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(client, field, value)

    await session.commit()
    await session.refresh(client)
    return client


async def delete_client(
    session: AsyncSession,
    business_id: int,
    client_id: int,
) -> bool:
    """Delete a business's client; raise ClientHasInvoicesError if invoices exist."""
    client = await get_client(session, business_id, client_id)
    if client is None:
        return False

    has_invoice = await session.scalar(
        select(Invoice.id).where(Invoice.client_id == client_id).limit(1)
    )
    if has_invoice is not None:
        raise ClientHasInvoicesError

    await session.delete(client)
    await session.commit()
    return True
