"""Cliente do backend para a morfologia (`/morphology/analyze` e `/morphology/context`)."""

from typing import Any

from frontend.components.backend_client import post_json

ANALYZE_PATH = "/morphology/analyze"
CONTEXT_PATH = "/morphology/context"
DEFAULT_SOURCE = "dbsm"


def _feature(geometry: dict[str, Any]) -> dict[str, Any]:
    return {"type": "Feature", "geometry": geometry, "properties": {}}


def fetch_morphology(
    geometry: dict[str, Any],
    data_source: str = DEFAULT_SOURCE,
    calibration_region: str | None = None,
) -> tuple[dict[str, Any] | None, str]:
    """Pede ao backend a análise de morfologia de uma área, com as pegadas para a vista 3D.

    Args:
        geometry: Polígono GeoJSON (geometria) em EPSG:4326.
        data_source: ``"dbsm"`` (UE-27) ou ``"auto"`` (OpenBuildingMap, mundo).
        calibration_region: Região cuja calibração corrige as alturas estimadas (só ``auto``).

    Returns:
        Um par (resposta, mensagem_de_erro); a mensagem é vazia se o pedido tiver sucesso.
    """
    payload: dict[str, Any] = {
        "geojson": _feature(geometry),
        "data_source": data_source,
        "include_detailed_metrics": False,
        "include_footprints": True,
    }
    if calibration_region:
        payload["calibration_region"] = calibration_region
    return post_json(ANALYZE_PATH, payload)


def fetch_context(
    geometry: dict[str, Any],
    buffer_m: int,
    data_source: str = DEFAULT_SOURCE,
    calibration_region: str | None = None,
) -> tuple[dict[str, Any] | None, str]:
    """Pede a comparação da área com a faixa que a rodeia.

    Args:
        geometry: Polígono GeoJSON (geometria) em EPSG:4326.
        buffer_m: Largura da faixa envolvente, em metros.
        data_source: A mesma fonte usada na análise da área.
        calibration_region: A mesma calibração usada na análise da área.

    Returns:
        Um par (resposta, mensagem_de_erro); a mensagem é vazia se o pedido tiver sucesso.
    """
    payload: dict[str, Any] = {
        "geojson": _feature(geometry),
        "buffer_m": buffer_m,
        "data_source": data_source,
    }
    if calibration_region:
        payload["calibration_region"] = calibration_region
    return post_json(CONTEXT_PATH, payload)
