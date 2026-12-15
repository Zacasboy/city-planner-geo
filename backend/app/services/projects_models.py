"""Modelos de projetos e áreas guardadas (tabelas `projects` e `analysis_areas`)."""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field

NAME_MAX = 120
DESCRIPTION_MAX = 2000


class ProjectIn(BaseModel):
    """Dados para criar um projeto."""

    name: str = Field(min_length=1, max_length=NAME_MAX)
    description: str | None = Field(default=None, max_length=DESCRIPTION_MAX)


class ProjectUpdate(BaseModel):
    """Alteração parcial de um projeto."""

    name: str | None = Field(default=None, min_length=1, max_length=NAME_MAX)
    description: str | None = Field(default=None, max_length=DESCRIPTION_MAX)


class Project(BaseModel):
    """Um projeto do utilizador."""

    id: UUID
    name: str
    description: str | None = None
    created_at: datetime
    updated_at: datetime


class ProjectList(BaseModel):
    """Página de projetos, do mais recente para o mais antigo."""

    items: list[Project]
    limit: int
    offset: int


class AreaIn(BaseModel):
    """Área a guardar num projeto, em GeoJSON WGS84."""

    name: str = Field(min_length=1, max_length=NAME_MAX)
    geojson: dict[str, Any] = Field(
        ..., description="GeoJSON Polygon (or Feature of one) in EPSG:4326"
    )


class SavedArea(BaseModel):
    """Uma área guardada, com a geometria em GeoJSON WGS84."""

    id: UUID
    project_id: UUID
    name: str
    geometry: dict[str, Any]
    created_at: datetime


class AreaList(BaseModel):
    """Página de áreas de um projeto."""

    items: list[SavedArea]
    limit: int
    offset: int
