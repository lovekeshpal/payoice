from datetime import datetime, timezone
from itertools import count

from fastapi import APIRouter, status

from app.modules.clients.schemas import ClientCreate, ClientRead

router = APIRouter(prefix="/clients", tags=["clients"])

_clients: dict[int, ClientRead] = {}
_ids = count(start=1)


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_client(payload: ClientCreate) -> ClientRead:
    client = ClientRead(
        id=next(_ids),
        created_at=datetime.now(timezone.utc),
        **payload.model_dump(),
    )
    _clients[client.id] = client
    return client


@router.get("")
async def list_clients() -> list[ClientRead]:
    return list(_clients.values())