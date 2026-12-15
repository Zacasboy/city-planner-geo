"""Rotas de projetos e áreas guardadas (`/projects`).

Cada pedido usa o JWT do utilizador no Supabase, por isso a RLS garante que só vê e altera os
seus projetos. Apagar é soft delete. Outro utilizador, ou um projeto apagado, dá 404.
"""

import asyncio
from collections.abc import Callable
from typing import Annotated, Any, TypeVar
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.security import HTTPAuthorizationCredentials

from backend.app.auth import security
from backend.app.services.projects_models import (
    AreaIn,
    AreaList,
    Project,
    ProjectIn,
    ProjectList,
    ProjectUpdate,
    SavedArea,
)
from backend.app.services.projects_repository import NotFoundError, ProjectsRepository

router = APIRouter(prefix="/projects", tags=["projects"])

T = TypeVar("T")
DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 100
Limit = Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)]
Offset = Annotated[int, Query(ge=0)]


def get_repository(
    credentials: Annotated[HTTPAuthorizationCredentials, Depends(security)],
) -> ProjectsRepository:
    """Repositório com o token do pedido (já validado pela dependência do router)."""
    return ProjectsRepository(credentials.credentials)


Repository = Annotated[ProjectsRepository, Depends(get_repository)]


async def _call(work: Callable[..., T], *args: Any) -> T:
    """Corre o pedido ao Supabase numa thread e traduz «não existe» em 404 e áreas em 400."""
    try:
        return await asyncio.to_thread(work, *args)
    except NotFoundError as error:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, detail="Project or area not found"
        ) from error
    except ValueError as error:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=str(error)) from error


@router.get("", summary="List my projects")
async def list_projects(
    repo: Repository, limit: Limit = DEFAULT_PAGE_SIZE, offset: Offset = 0
) -> ProjectList:
    """Lista os projetos do utilizador, do mais recentemente alterado para o mais antigo."""
    rows = await _call(repo.list_projects, limit, offset)
    return ProjectList(items=[Project(**row) for row in rows], limit=limit, offset=offset)


@router.post("", status_code=status.HTTP_201_CREATED, summary="Create a project")
async def create_project(body: ProjectIn, repo: Repository) -> Project:
    """Cria um projeto do utilizador autenticado."""
    return Project(**await _call(repo.create_project, body.name, body.description))


@router.patch("/{project_id}", summary="Rename or describe a project")
async def update_project(project_id: UUID, body: ProjectUpdate, repo: Repository) -> Project:
    """Altera o nome e/ou a descrição de um projeto."""
    changes = body.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="Nothing to change")
    return Project(**await _call(repo.update_project, str(project_id), changes))


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete a project")
async def delete_project(project_id: UUID, repo: Repository) -> None:
    """Apaga um projeto (soft delete: fica na base de dados com ``deleted_at``)."""
    await _call(repo.delete_project, str(project_id))


@router.get("/{project_id}/areas", summary="List the areas of a project")
async def list_areas(
    project_id: UUID, repo: Repository, limit: Limit = DEFAULT_PAGE_SIZE, offset: Offset = 0
) -> AreaList:
    """Lista as áreas guardadas num projeto, em GeoJSON WGS84."""
    rows = await _call(repo.list_areas, str(project_id), limit, offset)
    return AreaList(items=[SavedArea(**row) for row in rows], limit=limit, offset=offset)


@router.post("/{project_id}/areas", status_code=status.HTTP_201_CREATED, summary="Save an area")
async def add_area(project_id: UUID, body: AreaIn, repo: Repository) -> SavedArea:
    """Guarda uma área (um polígono WGS84, corrigido com ``make_valid``) num projeto."""
    return SavedArea(**await _call(repo.add_area, str(project_id), body.name, body.geojson))


@router.delete(
    "/{project_id}/areas/{area_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete an area",
)
async def delete_area(project_id: UUID, area_id: UUID, repo: Repository) -> None:
    """Apaga uma área (soft delete)."""
    await _call(repo.delete_area, str(project_id), str(area_id))
