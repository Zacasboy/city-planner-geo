"""Cliente do backend para materiais (`/materials/suggest`) e IFC (`/bim/quantities`)."""

from typing import Any

from frontend.components.backend_client import get_json, post_bytes

CATEGORIES = ("structural", "reinforcement", "masonry", "insulation", "glazing")
SUGGEST_PATH = "/materials/suggest"
QUANTITIES_PATH = "/bim/quantities"


def fetch_materials(
    category: str,
    basis: str,
    carbon_metric: str,
    sort: str,
    exposure: str,
    costs: dict[str, float],
) -> tuple[dict[str, Any] | None, str]:
    """Pede materiais de uma categoria ordenados por carbono (ou pelos custos do utilizador).

    Args:
        category: Categoria do catálogo.
        basis: `per_kg`, `per_m3` ou `per_m2`.
        carbon_metric: `fossil` ou `total`.
        sort: `carbon` ou `cost`.
        exposure: `general`, `humid` ou `coastal`.
        costs: Custos do utilizador por material, na mesma unidade da base.

    Returns:
        Um par (resposta, mensagem_de_erro); a mensagem é vazia se o pedido tiver sucesso.
    """
    params: dict[str, Any] = {
        "category": category,
        "basis": basis,
        "carbon_metric": carbon_metric,
        "sort": sort,
        "exposure": exposure,
    }
    if costs:
        params["cost"] = [f"{material_id}:{value}" for material_id, value in costs.items()]
    return get_json(SUGGEST_PATH, params)


def fetch_catalogue_per_m3(carbon_metric: str) -> tuple[list[dict[str, Any]], str]:
    """Junta os materiais de todas as categorias que têm valor por m3.

    Args:
        carbon_metric: `fossil` ou `total`.

    Returns:
        Um par (materiais, mensagem_de_erro); a lista fica vazia se algum pedido falhar.
    """
    materials: list[dict[str, Any]] = []
    for category in CATEGORIES:
        data, error = fetch_materials(category, "per_m3", carbon_metric, "carbon", "general", {})
        if error or data is None:
            return [], error
        materials.extend(data["results"])
    return materials, ""


def fetch_ifc_quantities(
    content: bytes, include_proxies: bool
) -> tuple[dict[str, Any] | None, str]:
    """Envia um ficheiro IFC e devolve as quantidades levantadas.

    Args:
        content: Conteúdo do ficheiro `.ifc`.
        include_proxies: Se os `IfcBuildingElementProxy` entram no total.

    Returns:
        Um par (resposta, mensagem_de_erro); a mensagem é vazia se o pedido tiver sucesso.
    """
    return post_bytes(QUANTITIES_PATH, content, {"include_proxies": str(include_proxies).lower()})
