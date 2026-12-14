"""Cliente do backend para a morfologia (`/morphology/analyze` e `/morphology/context`)."""

from typing import Any

from frontend.components.backend_client import post_json

ANALYZE_PATH = "/morphology/analyze"
CONTEXT_PATH = "/morphology/context"


def _feature(geometry: dict[str, Any]) -> dict[str, Any]:
    return {"type": "Feature", "geometry": geometry, "properties": {}}


def fetch_morphology(geometry: dict[str, Any]) -> tuple[dict[str, Any] | None, str]:
    """Pede ao backend a análise de morfologia de uma área, com as pegadas para a vista 3D.

    Args:
        geometry: Polígono GeoJSON (geometria) em EPSG:4326.

    Returns:
        Um par (resposta, mensagem_de_erro); a mensagem é vazia se o pedido tiver sucesso.
    """
    payload = {
        "geojson": _feature(geometry),
        "include_detailed_metrics": False,
        "include_footprints": True,
    }
    return post_json(ANALYZE_PATH, payload)


def fetch_context(geometry: dict[str, Any], buffer_m: int) -> tuple[dict[str, Any] | None, str]:
    """Pede a comparação da área com a faixa que a rodeia.

    Args:
        geometry: Polígono GeoJSON (geometria) em EPSG:4326.
        buffer_m: Largura da faixa envolvente, em metros.

    Returns:
        Um par (resposta, mensagem_de_erro); a mensagem é vazia se o pedido tiver sucesso.
    """
    return post_json(CONTEXT_PATH, {"geojson": _feature(geometry), "buffer_m": buffer_m})
