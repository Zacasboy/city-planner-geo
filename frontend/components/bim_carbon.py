"""Carbono incorporado A1-A3 de um modelo IFC: volume por material × GWP do catálogo.

A atribuição material IFC → material do catálogo é feita pelo utilizador; não se adivinha
pelo nome. Só A1-A3 (produção): sem transporte, obra, uso nem fim de vida.
"""

from typing import Any

NOT_ASSIGNED = "— not assigned —"
KG_PER_TONNE = 1000.0


def label(material: dict[str, Any]) -> str:
    """Texto do material do catálogo na lista de escolha."""
    return f"{material['name']} ({material['id']})"


def estimate(
    by_material: list[dict[str, Any]],
    assignments: dict[str, str],
    catalogue: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], float, float]:
    """Calcula o carbono por material IFC com os materiais do catálogo atribuídos.

    Args:
        by_material: Linhas `by_material` da resposta de `/bim/quantities`.
        assignments: Material IFC → texto do material do catálogo (ver `label`).
        catalogue: Materiais com GWP por m3 (de `/materials/suggest`).

    Returns:
        Uma tripla (linhas, carbono total em kg CO2e, volume sem atribuição em m3).
    """
    by_label = {label(material): material for material in catalogue}
    rows: list[dict[str, Any]] = []
    total_kg = 0.0
    unassigned_m3 = 0.0
    for item in by_material:
        chosen = by_label.get(assignments.get(item["material"], NOT_ASSIGNED))
        if chosen is None:
            unassigned_m3 += item["volume_m3"]
            continue
        kg = item["volume_m3"] * chosen["gwp"]
        total_kg += kg
        rows.append(
            {
                "IFC material": item["material"],
                "Catalogue material": chosen["name"],
                "Volume (m³)": item["volume_m3"],
                "GWP (kg CO₂e/m³)": chosen["gwp"],
                "Carbon A1-A3 (kg CO₂e)": kg,
            }
        )
    return rows, total_kg, unassigned_m3
