from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.clients.models import Client
from app.modules.clients.schemas import ClientCreate, ClientUpdate


async def create_client(session: AsyncSession, payload: ClientCreate) -> Client:
    """Create and persist a new client."""
    client = Client(**payload.model_dump())
    session.add(client)
    await session.commit()
    await session.refresh(client)
    return client


async def list_clients(
    session: AsyncSession,
    *,
    limit: int = 20,
    offset: int = 0,
    q: str | None = None,
) -> list[Client]:
    """List clients with pagination and optional case-insensitive name search."""
    stmt = select(Client).order_by(Client.id)
    if q:
        stmt = stmt.where(func.lower(Client.name).contains(q.lower(), autoescape=True))
    stmt = stmt.limit(limit).offset(offset)
    result = await session.scalars(stmt)
    return list(result.all())


async def get_client(session: AsyncSession, client_id: int) -> Client | None:
    """Fetch a single client by primary key, or None if missing."""
    return await session.get(Client, client_id)


async def update_client(
    session: AsyncSession,
    client_id: int,
    payload: ClientUpdate,
) -> Client | None:
    """Partially update a client, returning None if it does not exist."""
    client = await session.get(Client, client_id)
    if client is None:
        return None

    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(client, field, value)

    await session.commit()
    await session.refresh(client)
    return client


async def delete_client(session: AsyncSession, client_id: int) -> bool:
    """Delete a client by primary key; return True if deleted, False if missing."""
    client = await session.get(Client, client_id)
    if client is None:
        return False

    await session.delete(client)
    await session.commit()
    return True
