"""Exportação CSV segura para folhas de cálculo (sem execução de fórmulas)."""

from typing import Any

import pandas as pd

FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def _safe(value: Any) -> Any:
    if isinstance(value, str) and value.startswith(FORMULA_PREFIXES):
        return "'" + value
    return value


def to_safe_csv(table: pd.DataFrame, index: bool = False) -> str:
    """CSV em que as células de texto que começam por `=`, `+`, `-` ou `@` levam um apóstrofo.

    Nomes vindos de ficheiros enviados (por exemplo materiais de um IFC) não devem ser
    interpretados como fórmulas ao abrir o CSV no Excel ou no LibreOffice.

    Args:
        table: Tabela a exportar.
        index: Se o índice entra como primeira coluna.

    Returns:
        O texto CSV.
    """
    frame = table.reset_index() if index else table
    return frame.map(_safe).rename(columns=_safe).to_csv(index=False)
