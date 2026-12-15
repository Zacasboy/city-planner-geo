"""Carbono incorporado A1-A3 de um modelo IFC: volume por material × GWP do catálogo.

A atribuição material IFC → material do catálogo é feita pelo utilizador; não se adivinha
pelo nome. Só A1-A3 (produção): sem transporte, obra, uso nem fim de vida.
"""

from typing import Any

from frontend.components.i18n import t

NOT_ASSIGNED = "— not assigned —"


def label(material: dict[str, Any]) -> str:
    """Texto do material do catálogo na lista de escolha."""
    return f"{material['name']} ({material['id']})"


def estimate(
    by_material: list[dict[str, Any]],
    assignments: list[str],
    catalogue: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], float, float]:
    """Calcula o carbono por grupo de material IFC com os materiais do catálogo atribuídos.

    Args:
        by_material: Linhas `by_material` da resposta de `/bim/quantities`.
        assignments: Para cada linha de `by_material`, o texto escolhido (ver `label`).
        catalogue: Materiais com GWP por m3 (de `/materials/suggest`).

    Returns:
        Uma tripla (uma linha por grupo, incluindo os sem atribuição; carbono total atribuído
        em kg CO2e; volume sem atribuição em m3).
    """
    by_label = {label(material): material for material in catalogue}
    rows: list[dict[str, Any]] = []
    total_kg = 0.0
    unassigned_m3 = 0.0
    carbon_column = t("bim.col_carbon")
    for item, choice in zip(by_material, assignments, strict=True):
        chosen = by_label.get(choice)
        row: dict[str, Any] = {
            t("bim.col_ifc_material"): item["material"],
            t("bim.col_catalogue"): chosen["name"] if chosen else "",
            t("bim.col_volume"): item["volume_m3"],
            t("bim.col_gwp"): chosen["gwp"] if chosen else None,
            carbon_column: None,
        }
        if chosen is None:
            unassigned_m3 += item["volume_m3"]
        else:
            row[carbon_column] = item["volume_m3"] * chosen["gwp"]
            total_kg += row[carbon_column]
        rows.append(row)
    return rows, total_kg, unassigned_m3
