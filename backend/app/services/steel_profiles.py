"""Catálogo de perfis de aço laminados a quente IPE, HEA e HEB (T1.6c).

As dimensões nominais (h, b, tw, tf, r em mm) seguem a EN 10365. A área, o momento de inércia
em torno do eixo forte e a área de corte são calculados a partir da geometria, incluindo os
raios de concordância; os testes comparam-nos com os valores tabelados (erro < 1 %).
"""

import math
import re
from typing import NamedTuple

MM_TO_M = 1e-3
PROFILE_PATTERN = re.compile(r"^\s*(IPE|HEA|HEB)\s*(\d{2,3})\s*$", re.IGNORECASE)


class ProfileDimensions(NamedTuple):
    """Dimensões nominais de um perfil em I, em mm."""

    height: float
    width: float
    web_thickness: float
    flange_thickness: float
    root_radius: float


class ProfileSection(NamedTuple):
    """Propriedades de um perfil em unidades SI, em torno do eixo forte."""

    name: str
    area_m2: float
    moment_of_inertia_m4: float
    height_m: float
    shear_area_m2: float


def _rows(data: str) -> dict[int, ProfileDimensions]:
    table: dict[int, ProfileDimensions] = {}
    for line in data.strip().splitlines():
        size, *dims = (float(value) for value in line.split())
        table[int(size)] = ProfileDimensions(*dims)
    return table


# size  h  b  tw  tf  r
_IPE = _rows("""
80 80 46 3.8 5.2 5
100 100 55 4.1 5.7 7
120 120 64 4.4 6.3 7
140 140 73 4.7 6.9 7
160 160 82 5.0 7.4 9
180 180 91 5.3 8.0 9
200 200 100 5.6 8.5 12
220 220 110 5.9 9.2 12
240 240 120 6.2 9.8 15
270 270 135 6.6 10.2 15
300 300 150 7.1 10.7 15
330 330 160 7.5 11.5 18
360 360 170 8.0 12.7 18
400 400 180 8.6 13.5 21
450 450 190 9.4 14.6 21
500 500 200 10.2 16.0 21
550 550 210 11.1 17.2 24
600 600 220 12.0 19.0 24
""")
_HEA = _rows("""
100 96 100 5.0 8.0 12
120 114 120 5.0 8.0 12
140 133 140 5.5 8.5 12
160 152 160 6.0 9.0 15
180 171 180 6.0 9.5 15
200 190 200 6.5 10.0 18
220 210 220 7.0 11.0 18
240 230 240 7.5 12.0 21
260 250 260 7.5 12.5 24
280 270 280 8.0 13.0 24
300 290 300 8.5 14.0 27
320 310 300 9.0 15.5 27
340 330 300 9.5 16.5 27
360 350 300 10.0 17.5 27
400 390 300 11.0 19.0 27
450 440 300 11.5 21.0 27
500 490 300 12.0 23.0 27
""")
_HEB = _rows("""
100 100 100 6.0 10.0 12
120 120 120 6.5 11.0 12
140 140 140 7.0 12.0 12
160 160 160 8.0 13.0 15
180 180 180 8.5 14.0 15
200 200 200 9.0 15.0 18
220 220 220 9.5 16.0 18
240 240 240 10.0 17.0 21
260 260 260 10.0 17.5 24
280 280 280 10.5 18.0 24
300 300 300 11.0 19.0 27
320 320 300 11.5 20.5 27
340 340 300 12.0 21.5 27
360 360 300 12.5 22.5 27
400 400 300 13.5 24.0 27
450 450 300 14.0 26.0 27
500 500 300 14.5 28.0 27
""")
PROFILE_FAMILIES: dict[str, dict[int, ProfileDimensions]] = {
    "IPE": _IPE,
    "HEA": _HEA,
    "HEB": _HEB,
}


def profile_names() -> list[str]:
    """Lista os perfis disponíveis, por família e tamanho (ex.: ``"IPE 300"``)."""
    return [f"{family} {size}" for family, table in PROFILE_FAMILIES.items() for size in table]


def _fillet_terms(radius: float) -> tuple[float, float, float]:
    """Área, distância do centroide ao canto e inércia própria de um raio de concordância."""
    area = (1 - math.pi / 4) * radius**2
    centroid = radius * (10 - 3 * math.pi) / (12 - 3 * math.pi)
    inertia_at_edge = radius**4 * (1 / 3 - math.pi / 16)
    return area, centroid, inertia_at_edge - area * centroid**2


def _section_mm(dims: ProfileDimensions) -> tuple[float, float, float]:
    """Área (mm²), inércia no eixo forte (mm⁴) e área de corte Avz (mm²)."""
    h, b, tw, tf, r = dims
    fillet_area, fillet_c, fillet_inertia = _fillet_terms(r)
    web_height = h - 2 * tf
    area = 2 * b * tf + web_height * tw + 4 * fillet_area
    fillet_arm = h / 2 - tf - fillet_c
    inertia = (b * h**3 - (b - tw) * web_height**3) / 12 + 4 * (
        fillet_inertia + fillet_area * fillet_arm**2
    )
    # EN 1993-1-1, 6.2.6(3)(a): perfis I e H laminados, carga paralela à alma.
    shear_area = max(area - 2 * b * tf + (tw + 2 * r) * tf, web_height * tw)
    return area, inertia, shear_area


def _find_profile(name: str) -> tuple[str, ProfileDimensions]:
    """Nome normalizado e dimensões de um perfil; ``ValueError`` se não existir."""
    match = PROFILE_PATTERN.match(name)
    if match:
        family, size = match.group(1).upper(), int(match.group(2))
        dims = PROFILE_FAMILIES[family].get(size)
        if dims is not None:
            return f"{family} {size}", dims
    raise ValueError(f"Unknown steel profile '{name}'. Use, for example, 'IPE 300'")


def normalize_profile_name(name: str) -> str:
    """Nome do catálogo (``"heb200"`` passa a ``"HEB 200"``); ``ValueError`` se não existir."""
    return _find_profile(name)[0]


def get_profile_dimensions(name: str) -> ProfileDimensions:
    """Dimensões nominais de um perfil, em mm; ``ValueError`` se não existir."""
    return _find_profile(name)[1]


def get_profile(name: str) -> ProfileSection:
    """Devolve as propriedades de um perfil pelo nome.

    Args:
        name: Nome do perfil, por exemplo ``"IPE 300"``, ``"hea200"`` ou ``"HEB 500"``.

    Returns:
        Área, inércia, altura e área de corte em unidades SI.

    Raises:
        ValueError: Se o nome não corresponder a um perfil do catálogo.
    """
    normalized, dims = _find_profile(name)
    area, inertia, shear_area = _section_mm(dims)
    return ProfileSection(
        name=normalized,
        area_m2=area * MM_TO_M**2,
        moment_of_inertia_m4=inertia * MM_TO_M**4,
        height_m=dims.height * MM_TO_M,
        shear_area_m2=shear_area * MM_TO_M**2,
    )
