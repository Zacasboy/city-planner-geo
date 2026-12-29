"""Cliente Python síncrono da API do City Planner Geo (T3.3).

Exemplo:
    >>> from cityplanner_sdk import CityPlannerClient
    >>> with CityPlannerClient("https://<api>", api_key="cpg_...") as api:
    ...     beam = api.analyze_beam(length=6, profile="IPE 300", youngs_modulus=210e9,
    ...                             density=7850, yield_stress=355e6, uniform_load=10_000,
    ...                             supports=[{"position": 0, "type": "pin"},
    ...                                       {"position": 6, "type": "roller"}])
"""

import time
from types import TracebackType
from typing import Any, Literal, Self

import httpx

from cityplanner_sdk.errors import CityPlannerError

DEFAULT_TIMEOUT_S = 60.0
RETRY_STATUSES = frozenset({429, 502, 503, 504})
DEFAULT_RETRIES = 2
BACKOFF_BASE_S = 1.0
MAX_WAIT_S = 30.0
ExportFormat = Literal["geojson", "gpkg", "shp"]


def _message(response: httpx.Response) -> str:
    try:
        return str(response.json()["error"]["message"])
    except (ValueError, KeyError, TypeError):
        return response.text[:200] or response.reason_phrase


def _retry_after(response: httpx.Response) -> int | None:
    value = response.headers.get("Retry-After", "")
    return int(value) if value.isdigit() else None


class CityPlannerClient:
    """Cliente da API. Autentica com uma chave de API (``X-API-Key``) ou com o JWT da sessão.

    Args:
        base_url: Endereço da API, por exemplo ``https://city-planner-geo-api.onrender.com``.
        api_key: Chave de API (``cpg_...``), criada na página API keys.
        token: Em alternativa, o JWT da sessão Supabase (necessário para os projetos).
        timeout_s: Tempo máximo de cada pedido.
        retries: Novas tentativas em 429, 502, 503 e 504, com espera exponencial ou a indicada
            em ``Retry-After`` (no máximo 30 s).
        http_client: Cliente ``httpx`` próprio (testes ou proxies); o SDK não o fecha.
    """

    def __init__(
        self,
        base_url: str,
        *,
        api_key: str | None = None,
        token: str | None = None,
        timeout_s: float = DEFAULT_TIMEOUT_S,
        retries: int = DEFAULT_RETRIES,
        http_client: httpx.Client | None = None,
    ) -> None:
        """Prepara o cliente; não faz nenhum pedido."""
        if bool(api_key) == bool(token):
            raise ValueError("Pass exactly one of api_key or token")
        self._headers = {"X-API-Key": api_key} if api_key else {"Authorization": f"Bearer {token}"}
        self._base_url = base_url.rstrip("/")
        self._retries = retries
        self._owns_client = http_client is None
        self._http = http_client or httpx.Client(timeout=timeout_s)

    def __enter__(self) -> Self:
        """Usa o cliente num bloco ``with``."""
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        """Fecha as ligações no fim do bloco ``with``."""
        self.close()

    def close(self) -> None:
        """Fecha as ligações (se o cliente ``httpx`` for do SDK)."""
        if self._owns_client:
            self._http.close()

    def _request(self, method: str, path: str, **kwargs: Any) -> httpx.Response:
        headers = self._headers | kwargs.pop("headers", {})
        for attempt in range(self._retries + 1):
            response = self._http.request(
                method, f"{self._base_url}{path}", headers=headers, **kwargs
            )
            if response.status_code not in RETRY_STATUSES or attempt == self._retries:
                break
            wait = _retry_after(response) or BACKOFF_BASE_S * 2**attempt
            time.sleep(min(wait, MAX_WAIT_S))
        if response.is_error:
            raise CityPlannerError(
                response.status_code,
                _message(response),
                response.headers.get("X-Request-ID"),
                _retry_after(response),
            )
        return response

    def _json(self, method: str, path: str, **kwargs: Any) -> Any:
        response = self._request(method, path, **kwargs)
        return response.json() if response.content else None

    # Estrutural ---------------------------------------------------------------

    def analyze_beam(self, **beam: Any) -> dict[str, Any]:
        """Analisa uma viga (``POST /structural/beam``); os argumentos são os campos do pedido."""
        result: dict[str, Any] = self._json("POST", "/structural/beam", json=beam)
        return result

    def steel_profiles(self) -> list[dict[str, Any]]:
        """Catálogo de perfis IPE, HEA e HEB com as propriedades em SI."""
        return list(self._json("GET", "/structural/profiles")["profiles"])

    def check_steel_reuse(self, **member: Any) -> dict[str, Any]:
        """Triagem de um perfil usado (``POST /structural/reuse``); não estima a capacidade."""
        result: dict[str, Any] = self._json("POST", "/structural/reuse", json=member)
        return result

    # Área e contexto ------------------------------------------------------------

    def measure_area(self, geojson: dict[str, Any]) -> dict[str, Any]:
        """Valida e mede uma área GeoJSON WGS84 (``POST /geo/area``); área em m²."""
        result: dict[str, Any] = self._json("POST", "/geo/area", json={"geojson": geojson})
        return result

    def species_in_area(self, geojson: dict[str, Any], **options: Any) -> dict[str, Any]:
        """Espécies com registos GBIF na área (``POST /ecology/area-species``)."""
        body = {"geojson": geojson, **options}
        result: dict[str, Any] = self._json("POST", "/ecology/area-species", json=body)
        return result

    def land_cover(self, geojson: dict[str, Any]) -> dict[str, Any]:
        """Cobertura do solo em qualquer país (``POST /ecology/land-cover``); áreas em m²."""
        body = {"geojson": geojson}
        result: dict[str, Any] = self._json("POST", "/ecology/land-cover", json=body)
        return result

    def forest_overlap(self, geojson: dict[str, Any]) -> dict[str, Any]:
        """Sobreposição com o regime florestal (Portugal continental)."""
        result: dict[str, Any] = self._json("POST", "/forest/overlap", json={"geojson": geojson})
        return result

    def morphology(self, geojson: dict[str, Any], **options: Any) -> dict[str, Any]:
        """Morfologia urbana da área; aceita uma geometria ou um Feature GeoJSON."""
        feature = geojson
        if geojson.get("type") not in ("Feature", "FeatureCollection"):
            feature = {"type": "Feature", "geometry": geojson, "properties": {}}
        body = {"geojson": feature, **options}
        result: dict[str, Any] = self._json("POST", "/morphology/analyze", json=body)
        return result

    def suggest_materials(self, category: str, **options: Any) -> dict[str, Any]:
        """Materiais de uma categoria ordenados por carbono A1-A3 (``GET /materials/suggest``)."""
        params = {"category": category, **options}
        result: dict[str, Any] = self._json("GET", "/materials/suggest", params=params)
        return result

    # Exportação e relatórios -----------------------------------------------------

    def export(
        self,
        layers: dict[str, dict[str, Any]],
        fmt: ExportFormat = "gpkg",
        basename: str = "export",
    ) -> bytes:
        """Converte camadas GeoJSON num ficheiro para SIG e devolve os bytes."""
        response = self._request(
            "POST", f"/export/{fmt}", json={"layers": layers}, params={"basename": basename}
        )
        return response.content

    def create_report(
        self,
        beam_data: dict[str, Any],
        analysis_results: dict[str, Any],
        idempotency_key: str | None = None,
        **sections: Any,
    ) -> str:
        """Gera o relatório PDF e devolve o ``report_id``.

        Args:
            beam_data: O pedido da viga.
            analysis_results: O resultado de :meth:`analyze_beam`.
            idempotency_key: Repetir a mesma chave devolve o mesmo relatório (8 a 128 caracteres).
            **sections: ``ecology``, ``land_cover``, ``morphology`` ou ``materials``, opcionais.
        """
        headers = {"Idempotency-Key": idempotency_key} if idempotency_key else {}
        body = {"beam_data": beam_data, "analysis_results": analysis_results, **sections}
        result = self._json("POST", "/reports/structural", json=body, headers=headers)
        return str(result["report_id"])

    def list_reports(self, limit: int = 20, offset: int = 0) -> list[dict[str, Any]]:
        """Relatórios guardados, do mais recente para o mais antigo."""
        params = {"limit": limit, "offset": offset}
        return list(self._json("GET", "/reports", params=params)["items"])

    def download_report(self, report_id: str) -> bytes:
        """Conteúdo PDF de um relatório."""
        return self._request("GET", f"/reports/{report_id}").content

    # Dados regionais --------------------------------------------------------------

    def upload_heights(self, region: str, csv_content: bytes | str) -> dict[str, Any]:
        """Guarda alturas medidas (CSV com ``longitude``, ``latitude`` e ``height_m``)."""
        headers = {"Content-Type": "text/csv"}
        result: dict[str, Any] = self._json(
            "POST", f"/regional-data/{region}", content=csv_content, headers=headers
        )
        return result

    def list_regional_data(self, limit: int = 20, offset: int = 0) -> list[dict[str, Any]]:
        """Conjuntos de medições guardados, do mais recente para o mais antigo."""
        params = {"limit": limit, "offset": offset}
        return list(self._json("GET", "/regional-data", params=params)["items"])

    def calibrate_heights(self, region: str, dataset_id: str) -> dict[str, Any]:
        """Adapta as alturas estimadas a uma região; usa ``calibration_region`` na morfologia."""
        body = {"region": region, "dataset_id": dataset_id}
        result: dict[str, Any] = self._json("POST", "/calibrations", json=body)
        return result

    # Projetos (só com o token da sessão) -----------------------------------------

    def list_projects(self, limit: int = 20, offset: int = 0) -> list[dict[str, Any]]:
        """Projetos do utilizador. Exige ``token`` (as chaves de API não chegam)."""
        params = {"limit": limit, "offset": offset}
        return list(self._json("GET", "/projects", params=params)["items"])

    def project_areas(self, project_id: str) -> list[dict[str, Any]]:
        """Áreas guardadas num projeto, em GeoJSON WGS84. Exige ``token``."""
        return list(self._json("GET", f"/projects/{project_id}/areas")["items"])
