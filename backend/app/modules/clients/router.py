from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.modules.auth.dependencies import CurrentUser
from app.modules.clients import service
from app.modules.clients.schemas import ClientCreate, ClientRead, ClientUpdate

router = APIRouter(prefix="/clients", tags=["clients"])

SessionDep = Annotated[AsyncSession, Depends(get_session)]


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_client(
    payload: ClientCreate,
    current_user: CurrentUser,
    session: SessionDep,
) -> ClientRead:
    client = await service.create_client(session, current_user.business_id, payload)
    return ClientRead.model_validate(client)


@router.get("")
async def list_clients(
    current_user: CurrentUser,
    session: SessionDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    q: str | None = None,
) -> list[ClientRead]:
    clients = await service.list_clients(
        session,
        current_user.business_id,
        limit=limit,
        offset=offset,
        q=q,
    )
    return [ClientRead.model_validate(c) for c in clients]


@router.get("/{client_id}")
async def get_client(
    client_id: int,
    current_user: CurrentUser,
    session: SessionDep,
) -> ClientRead:
    client = await service.get_client(session, current_user.business_id, client_id)
    if client is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Client not found")
    return ClientRead.model_validate(client)


@router.patch("/{client_id}")
async def update_client(
    client_id: int,
    payload: ClientUpdate,
    current_user: CurrentUser,
    session: SessionDep,
) -> ClientRead:
    client = await service.update_client(session, current_user.business_id, client_id, payload)
    if client is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Client not found")
    return ClientRead.model_validate(client)


@router.delete("/{client_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_client(
    client_id: int,
    current_user: CurrentUser,
    session: SessionDep,
) -> Response:
    try:
        deleted = await service.delete_client(session, current_user.business_id, client_id)
    except service.ClientHasInvoicesError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot delete client with existing invoices",
        ) from exc
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Client not found")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
