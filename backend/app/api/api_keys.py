"""Rotas de gestão das chaves de API (`/api-keys`, T3.3). Só com a sessão (JWT)."""

import asyncio
from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from backend.app.auth import SessionToken
from backend.app.services.api_keys import MAX_ACTIVE_KEYS, ApiKeysRepository, TooManyKeysError
from backend.app.services.projects_repository import NotFoundError

router = APIRouter(prefix="/api-keys", tags=["api-keys"])


class ApiKeyIn(BaseModel):
    """Nome para reconhecer a chave (por exemplo, o sistema que a usa)."""

    name: str = Field(min_length=1, max_length=120)


class ApiKeyInfo(BaseModel):
    """Uma chave, sem o valor secreto."""

    id: UUID
    name: str
    prefix: str = Field(description="First characters of the key, to recognise it")
    created_at: datetime
    revoked_at: datetime | None = None


class NewApiKey(ApiKeyInfo):
    """Chave acabada de criar; ``key`` só aparece nesta resposta."""

    key: str = Field(description="Send it in the X-API-Key header. Shown only once")


class ApiKeyList(BaseModel):
    """Chaves do utilizador, ativas e revogadas."""

    items: list[ApiKeyInfo]


def get_repository(token: SessionToken) -> ApiKeysRepository:
    """Repositório com o token da sessão (a RLS limita às chaves do utilizador)."""
    return ApiKeysRepository(token)


Repository = Annotated[ApiKeysRepository, Depends(get_repository)]


@router.get("", summary="List my API keys")
async def list_keys(repo: Repository) -> ApiKeyList:
    """Lista as chaves do utilizador (sem o valor secreto)."""
    rows = await asyncio.to_thread(repo.list_keys)
    return ApiKeyList(items=[ApiKeyInfo(**row) for row in rows])


@router.post("", status_code=status.HTTP_201_CREATED, summary="Create an API key")
async def create_key(body: ApiKeyIn, repo: Repository) -> NewApiKey:
    """Cria uma chave de API. Guarda o valor de ``key``: não volta a ser mostrado.

    Raises:
        HTTPException: 409 se já existirem 10 chaves ativas.
    """
    try:
        return NewApiKey(**await asyncio.to_thread(repo.create_key, body.name))
    except TooManyKeysError as error:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail=f"You already have {MAX_ACTIVE_KEYS} active keys; revoke one first",
        ) from error


@router.delete("/{key_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Revoke an API key")
async def revoke_key(key_id: UUID, repo: Repository) -> None:
    """Revoga uma chave. Pode continuar a funcionar até 60 s noutras instâncias da API."""
    try:
        await asyncio.to_thread(repo.revoke_key, str(key_id))
    except NotFoundError as error:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="API key not found") from error
