"""Ilustração da página inicial: uma linha de edifícios desenhada com pequenos triângulos.

O SVG é gerado em Python com uma semente fixa, por isso é sempre igual e não precisa de
ficheiros nem de JavaScript.
"""

import math
import random
from functools import lru_cache

import streamlit as st

WIDTH = 640
HEIGHT = 520
GROUND_Y = 470
SEED = 2026
PARTICLES = 620
PALETTE = ("#8052ff", "#8052ff", "#ffb829", "#15846e", "#e0559a", "#4f8dff", "#ffffff")
# (x inicial, largura, altura) de cada edifício da silhueta, em píxeis do SVG.
SKYLINE = (
    (30, 70, 170),
    (105, 55, 260),
    (165, 80, 210),
    (250, 60, 380),
    (315, 90, 300),
    (410, 50, 230),
    (465, 75, 330),
    (545, 65, 190),
)
EDGE_SHARE = 0.55
SCATTER_SHARE = 0.12
SKY_TOP = 20


def _edge_point(rng: random.Random, x: float, w: float, h: float) -> tuple[float, float]:
    """Ponto no contorno de um edifício (fachadas e cobertura)."""
    top = GROUND_Y - h
    side = rng.random()
    if side < 0.25:
        return x + w * rng.random(), top
    edge_x = x if side < 0.62 else x + w
    return edge_x, top + h * rng.random()


def _point(rng: random.Random) -> tuple[float, float]:
    """Ponto da ilustração: contorno, interior de um edifício ou poeira no céu."""
    roll = rng.random()
    if roll < SCATTER_SHARE:
        return WIDTH * rng.random(), SKY_TOP + (GROUND_Y - SKY_TOP) * rng.random() ** 2
    x, w, h = rng.choice(SKYLINE)
    if roll < SCATTER_SHARE + EDGE_SHARE:
        px, py = _edge_point(rng, x, w, h)
        return px + rng.gauss(0, 3), py + rng.gauss(0, 3)
    return x + w * rng.random(), GROUND_Y - h * rng.random() ** 0.7


def _triangle(rng: random.Random, cx: float, cy: float) -> str:
    """Triângulo vazado com tamanho, rotação, cor e opacidade aleatórios."""
    size = rng.uniform(2.5, 8.5)
    angle = rng.uniform(0, 2 * math.pi)
    points = " ".join(
        f"{cx + size * math.cos(angle + k * 2 * math.pi / 3):.1f},"
        f"{cy + size * math.sin(angle + k * 2 * math.pi / 3):.1f}"
        for k in range(3)
    )
    color = rng.choice(PALETTE)
    opacity = rng.uniform(0.35, 1.0)
    return (
        f'<polygon points="{points}" fill="none" stroke="{color}" '
        f'stroke-width="1.1" stroke-opacity="{opacity:.2f}"/>'
    )


@lru_cache(maxsize=1)
def skyline_svg() -> str:
    """SVG completo da ilustração, sempre igual para a mesma semente."""
    rng = random.Random(SEED)  # noqa: S311 - desenho decorativo, não criptografia
    shapes = [_triangle(rng, *_point(rng)) for _ in range(PARTICLES)]
    ground = (
        f'<line x1="0" y1="{GROUND_Y + 12}" x2="{WIDTH}" y2="{GROUND_Y + 12}" '
        'stroke="#2a2a2a" stroke-width="1"/>'
    )
    return (
        f'<svg viewBox="0 0 {WIDTH} {HEIGHT}" xmlns="http://www.w3.org/2000/svg" '
        f'role="img" aria-label="City skyline">{ground}{"".join(shapes)}</svg>'
    )


def render_skyline() -> None:
    """Mostra a ilustração na coluna atual."""
    st.markdown(f'<div class="cpg-art">{skyline_svg()}</div>', unsafe_allow_html=True)
