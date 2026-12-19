"""Estilo visual da aplicação: o que o tema do ``.streamlit/config.toml`` não cobre.

Só CSS, sem JavaScript (R5). Cores: preto, branco, cinzas, violeta como único destaque
principal e âmbar para rótulos. Os blocos com ``key="hero"`` recebem o título grande.
"""

import html

import streamlit as st

SAFFRON = "#ffb829"
ASH = "#9a9a9a"
MAX_CONTENT_WIDTH_PX = 1280

_CSS = f"""
<style>
.block-container {{ max-width: {MAX_CONTENT_WIDTH_PX}px; padding-top: 3rem; }}
h1, h2, h3 {{ letter-spacing: -0.03em; }}
.st-key-hero h1 {{
  font-size: clamp(2.6rem, 5.2vw, 4.6rem); line-height: 1.02;
  font-weight: 400; letter-spacing: -0.04em; padding-bottom: 0.4rem;
}}
.st-key-hero p, .cpg-lead {{ font-size: 1.15rem; font-weight: 300; color: #d6d6d6; }}
.cpg-eyebrow {{
  display: inline-block; color: {SAFFRON}; font-size: 0.82rem; font-weight: 600;
  letter-spacing: 0.08em; text-transform: uppercase; margin-bottom: 0.6rem;
}}
.cpg-muted {{ color: {ASH}; font-weight: 300; }}
.cpg-art svg {{ width: 100%; height: auto; display: block; }}
.cpg-brand {{ display: flex; align-items: center; gap: 0.55rem; font-weight: 500;
  letter-spacing: -0.02em; font-size: 1.05rem; margin: 0.2rem 0 0.8rem; }}
.stButton button, .stFormSubmitButton button {{ font-weight: 600; letter-spacing: 0.02em; }}
.stButton button[kind="secondary"] {{ background: transparent; justify-content: flex-start; }}
.stButton button[kind="secondary"]:hover {{ border-color: #8052ff; color: #ffffff; }}
hr {{ border-color: #1f1f1f; }}
</style>
"""

_BRAND_MARK = (
    '<svg width="22" height="22" viewBox="0 0 22 22" aria-hidden="true">'
    '<defs><linearGradient id="cpg-g" x1="0" y1="0" x2="1" y2="1">'
    '<stop offset="0" stop-color="#8052ff"/><stop offset="1" stop-color="#15846e"/>'
    "</linearGradient></defs>"
    '<path d="M11 2 L20 19 L2 19 Z" fill="none" stroke="url(#cpg-g)" stroke-width="2.2"/>'
    "</svg>"
)


def apply_theme() -> None:
    """Injeta o CSS da aplicação; chamar uma vez por execução, antes das páginas."""
    st.markdown(_CSS, unsafe_allow_html=True)


def eyebrow(text: str) -> None:
    """Rótulo curto em maiúsculas, âmbar, por cima de um título."""
    st.markdown(f'<span class="cpg-eyebrow">{html.escape(text)}</span>', unsafe_allow_html=True)


def lead(text: str) -> None:
    """Parágrafo de introdução, maior e mais leve que o texto normal."""
    st.markdown(f'<p class="cpg-lead">{html.escape(text)}</p>', unsafe_allow_html=True)


def brand() -> None:
    """Marca da aplicação (símbolo e nome) para a barra lateral."""
    st.markdown(
        f'<div class="cpg-brand">{_BRAND_MARK}<span>City Planner Geo</span></div>',
        unsafe_allow_html=True,
    )
