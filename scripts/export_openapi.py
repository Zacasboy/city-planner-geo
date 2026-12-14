"""Exporta o esquema OpenAPI da API para `docs/openapi.json`.

Uso: `PYTHONPATH=. poetry run python scripts/export_openapi.py [--check]`.
Com `--check`, não escreve e termina com erro se o ficheiro estiver desatualizado.
"""

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

OUTPUT = Path(__file__).resolve().parent.parent / "docs" / "openapi.json"
# A configuração exige estas variáveis; para gerar o esquema bastam valores fictícios.
PLACEHOLDER_ENV = {
    "SUPABASE_URL": "https://example.supabase.co",
    "SUPABASE_PUBLISHABLE_KEY": "placeholder",
    "SUPABASE_SECRET_KEY": "placeholder",
}


def render_schema() -> str:
    """Gera o esquema OpenAPI da aplicação como JSON estável (chaves ordenadas)."""
    for name, value in PLACEHOLDER_ENV.items():
        os.environ.setdefault(name, value)
    from backend.app.main import app

    schema: dict[str, Any] = app.openapi()
    return json.dumps(schema, indent=2, ensure_ascii=False, sort_keys=True) + "\n"


def main() -> int:
    """Escreve ou verifica `docs/openapi.json`."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="only check that the file is current")
    args = parser.parse_args()
    rendered = render_schema()
    if args.check:
        current = OUTPUT.read_text(encoding="utf-8") if OUTPUT.exists() else ""
        if current != rendered:
            sys.stderr.write("docs/openapi.json is out of date; run scripts/export_openapi.py\n")
            return 1
        return 0
    # Escrita atómica: um processo interrompido não deixa o ficheiro vazio ou a meio.
    partial = OUTPUT.with_name(OUTPUT.name + ".tmp")
    partial.write_text(rendered, encoding="utf-8")
    partial.replace(OUTPUT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
