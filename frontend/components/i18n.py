"""Traduções da interface (T3.5): inglês e português europeu.

Os textos estão em ``frontend/locales/<língua>.json``. A língua vem da escolha do utilizador na
barra lateral ou, na primeira visita, da língua do navegador (``st.context.locale``). Uma chave
sem tradução cai para o inglês e, em último caso, mostra a própria chave.
"""

import json
from functools import lru_cache
from pathlib import Path

import streamlit as st

LOCALES_DIR = Path(__file__).resolve().parent.parent / "locales"
LANGUAGES = {"en": "English", "pt": "Português (PT)"}
DEFAULT_LANGUAGE = "en"
LANGUAGE_KEY = "language"


@lru_cache(maxsize=len(LANGUAGES))
def catalog(language: str) -> dict[str, str]:
    """Textos de uma língua, lidos uma vez do JSON."""
    path = LOCALES_DIR / f"{language}.json"
    texts: dict[str, str] = json.loads(path.read_text(encoding="utf-8"))
    return texts


def detect_language(locale: str | None) -> str:
    """Língua suportada para um locale do navegador (``pt-PT``, ``pt-BR`` → ``pt``)."""
    prefix = (locale or "").split("-")[0].lower()
    return prefix if prefix in LANGUAGES else DEFAULT_LANGUAGE


def current_language() -> str:
    """Língua escolhida nesta sessão; na primeira chamada, a do navegador."""
    if LANGUAGE_KEY not in st.session_state:
        st.session_state[LANGUAGE_KEY] = detect_language(getattr(st.context, "locale", None))
    language: str = st.session_state[LANGUAGE_KEY]
    return language


def t(key: str, **values: object) -> str:
    """Texto traduzido para a língua atual, com os ``{marcadores}`` preenchidos.

    Args:
        key: Chave do texto, por exemplo ``"sidebar.logout"``.
        **values: Valores dos marcadores do texto.
    """
    text = catalog(current_language()).get(key) or catalog(DEFAULT_LANGUAGE).get(key, key)
    return text.format(**values) if values else text


def render_language_selector() -> None:
    """Escolha da língua na barra lateral; muda a interface no próximo desenho da página."""
    codes = list(LANGUAGES)
    choice = st.selectbox(
        "Language / Idioma",
        codes,
        index=codes.index(current_language()),
        format_func=LANGUAGES.__getitem__,
        key="language_selector",
    )
    if choice and choice != st.session_state[LANGUAGE_KEY]:
        st.session_state[LANGUAGE_KEY] = choice
        st.rerun()
