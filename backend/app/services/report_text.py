"""Textos do relatório PDF em inglês e português europeu (T3.5).

Os textos estão em ``backend/app/locales/report_<língua>.json``. Uma chave sem tradução cai
para o inglês. Os valores vindos das fontes (nomes de espécies, materiais, notas) não são
traduzidos.
"""

import json
from functools import lru_cache
from pathlib import Path
from typing import Literal

LOCALES_DIR = Path(__file__).resolve().parent.parent / "locales"
ReportLanguage = Literal["en", "pt"]
DEFAULT_LANGUAGE: ReportLanguage = "en"


@lru_cache(maxsize=2)
def report_texts(language: ReportLanguage = DEFAULT_LANGUAGE) -> dict[str, str]:
    """Textos do relatório numa língua, completados com o inglês onde faltarem.

    Args:
        language: ``en`` ou ``pt``.
    """
    english = _load(DEFAULT_LANGUAGE)
    return english | _load(language) if language != DEFAULT_LANGUAGE else english


def _load(language: str) -> dict[str, str]:
    path = LOCALES_DIR / f"report_{language}.json"
    texts: dict[str, str] = json.loads(path.read_text(encoding="utf-8"))
    return texts
