"""Confirma que a tag, o `pyproject.toml` e o `__version__` do SDK têm a mesma versão.

Uso: `python scripts/check_sdk_version.py sdk-v0.1.0`. Só usa a biblioteca padrão.
"""

import re
import sys
import tomllib
from pathlib import Path

SDK = Path(__file__).resolve().parent.parent / "sdk"
TAG_PREFIX = "sdk-v"
EXPECTED_ARGS = 2


def sdk_versions(sdk: Path = SDK) -> tuple[str, str]:
    """Versões no ``pyproject.toml`` e em ``cityplanner_sdk/__init__.py``."""
    project = tomllib.loads((sdk / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    source = (sdk / "cityplanner_sdk" / "__init__.py").read_text(encoding="utf-8")
    match = re.search(r'^__version__ = "([^"]+)"$', source, re.MULTILINE)
    return str(project["version"]), match.group(1) if match else ""


def main(argv: list[str]) -> int:
    """Devolve 0 se as três versões coincidirem."""
    if len(argv) != EXPECTED_ARGS:
        sys.stderr.write(f"usage: {argv[0]} {TAG_PREFIX}<version>\n")
        return 2
    declared, module = sdk_versions()
    if not argv[1] == f"{TAG_PREFIX}{declared}" == f"{TAG_PREFIX}{module}":
        sys.stderr.write(f"tag {argv[1]}, pyproject {declared}, __version__ {module}\n")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
