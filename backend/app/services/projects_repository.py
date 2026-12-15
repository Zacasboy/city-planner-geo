"""Acesso às tabelas `projects` e `analysis_areas` do Supabase, com o token do utilizador.

Os pedidos vão ao PostgREST com o JWT do próprio utilizador (e não com a chave secreta), por
isso a RLS da base de dados decide o que cada um vê e altera (Rules R8). Apagar é soft delete
(`deleted_at`), como pede a R4.
"""

from datetime import UTC, datetime
from typing import Any

from postgrest import SyncPostgrestClient
from postgrest.exceptions import APIError
from shapely import wkb
from shapely.geometry import Polygon, mapping, shape

from backend.app.config import settings
from backend.app.services.geo_utils import parse_area

PROJECT_COLUMNS = "id,name,description,created_at,updated_at"
AREA_COLUMNS = "id,project_id,name,geom,created_at"
HTTP_TIMEOUT_S = 30
# Códigos do Postgres/PostgREST: RLS recusou, chave estrangeira inexistente, linha inexistente.
NOT_ALLOWED_CODES = {"42501", "23503", "PGRST116"}


class NotFoundError(Exception):
    """O projeto ou a área não existe, foi apagado ou é de outro utilizador."""


def area_to_ewkt(geojson: dict[str, Any]) -> str:
    """Valida a área e converte-a em EWKT (EPSG:4326) para a coluna ``geometry(Polygon)``.

    Raises:
        ValueError: Se não for uma área válida ou se, depois de corrigida, tiver várias partes.
    """
    geometry = parse_area(geojson)
    if not isinstance(geometry, Polygon):
        raise ValueError("Save one polygon at a time: this area has several parts.")
    return f"SRID=4326;{geometry.wkt}"


def geometry_to_geojson(value: Any) -> dict[str, Any]:
    """Converte o valor devolvido pelo PostgREST (GeoJSON ou EWKB em hex) em GeoJSON."""
    if isinstance(value, dict):
        return dict(mapping(shape(value)))
    return dict(mapping(wkb.loads(str(value), hex=True)))


def _area(row: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in row.items() if k != "geom"} | {
        "geometry": geometry_to_geojson(row["geom"])
    }


class ProjectsRepository:
    """Operações sobre projetos e áreas de um utilizador, sujeitas à RLS."""

    def __init__(self, access_token: str, client: SyncPostgrestClient | None = None) -> None:
        """Cria o cliente PostgREST com o token do utilizador (``client`` para testes)."""
        self._client = client or SyncPostgrestClient(
            f"{settings.SUPABASE_URL}/rest/v1",
            headers={
                "apikey": settings.SUPABASE_PUBLISHABLE_KEY,
                "Authorization": f"Bearer {access_token}",
            },
            timeout=HTTP_TIMEOUT_S,
        )

    def _one(self, rows: list[dict[str, Any]]) -> dict[str, Any]:
        if not rows:
            raise NotFoundError
        return rows[0]

    def _run(self, query: Any) -> list[dict[str, Any]]:
        try:
            rows: list[dict[str, Any]] = query.execute().data or []
        except APIError as error:
            if str(error.code) in NOT_ALLOWED_CODES:
                raise NotFoundError from error
            raise
        return rows

    def list_projects(self, limit: int, offset: int) -> list[dict[str, Any]]:
        """Projetos não apagados, do mais recentemente alterado para o mais antigo."""
        query = (
            self._client.from_("projects")
            .select(PROJECT_COLUMNS)
            .is_("deleted_at", "null")
            .order("updated_at", desc=True)
            .range(offset, offset + limit - 1)
        )
        return self._run(query)

    def create_project(self, name: str, description: str | None) -> dict[str, Any]:
        """Cria um projeto; o ``user_id`` vem do token (``default auth.uid()``)."""
        query = self._client.from_("projects").insert({"name": name, "description": description})
        return self._one(self._run(query))

    def update_project(self, project_id: str, changes: dict[str, Any]) -> dict[str, Any]:
        """Altera o nome ou a descrição de um projeto não apagado."""
        query = (
            self._client.from_("projects")
            .update(changes)
            .eq("id", project_id)
            .is_("deleted_at", "null")
        )
        return self._one(self._run(query))

    def delete_project(self, project_id: str) -> None:
        """Marca o projeto como apagado (soft delete)."""
        self.update_project(project_id, {"deleted_at": datetime.now(UTC).isoformat()})

    def list_areas(self, project_id: str, limit: int, offset: int) -> list[dict[str, Any]]:
        """Áreas não apagadas de um projeto não apagado, das mais recentes para as mais antigas."""
        self._project_exists(project_id)
        query = (
            self._client.from_("analysis_areas")
            .select(AREA_COLUMNS)
            .eq("project_id", project_id)
            .is_("deleted_at", "null")
            .order("created_at", desc=True)
            .range(offset, offset + limit - 1)
        )
        return [_area(row) for row in self._run(query)]

    def add_area(self, project_id: str, name: str, geojson: dict[str, Any]) -> dict[str, Any]:
        """Guarda uma área (um só polígono) num projeto do utilizador."""
        self._project_exists(project_id)
        row = {"project_id": project_id, "name": name, "geom": area_to_ewkt(geojson)}
        return _area(self._one(self._run(self._client.from_("analysis_areas").insert(row))))

    def delete_area(self, project_id: str, area_id: str) -> None:
        """Marca a área como apagada (soft delete)."""
        query = (
            self._client.from_("analysis_areas")
            .update({"deleted_at": datetime.now(UTC).isoformat()})
            .eq("id", area_id)
            .eq("project_id", project_id)
            .is_("deleted_at", "null")
        )
        self._one(self._run(query))

    def _project_exists(self, project_id: str) -> None:
        query = (
            self._client.from_("projects")
            .select("id")
            .eq("id", project_id)
            .is_("deleted_at", "null")
        )
        self._one(self._run(query))
