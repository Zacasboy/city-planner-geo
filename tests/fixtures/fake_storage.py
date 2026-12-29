"""Supabase Storage em memória para os testes: upload, download, list e remove."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from storage3.exceptions import StorageApiError


class FakeStorage:
    """Imita ``client.storage``; os ficheiros ficam em ``files[(bucket, caminho)]``."""

    def __init__(self) -> None:
        self.files: dict[tuple[str, str], tuple[bytes, datetime]] = {}
        self._clock = datetime(2026, 12, 29, tzinfo=UTC)

    @property
    def storage(self) -> FakeStorage:
        return self

    def from_(self, bucket: str) -> FakeBucket:
        return FakeBucket(self, bucket)

    def tick(self) -> datetime:
        self._clock += timedelta(seconds=1)
        return self._clock


class FakeBucket:
    """Um bucket do Storage falso."""

    def __init__(self, store: FakeStorage, name: str) -> None:
        self._store, self._name = store, name

    def upload(self, path: str, content: bytes, options: dict[str, str]) -> None:
        if (self._name, path) in self._store.files and options.get("upsert") != "true":
            raise StorageApiError("The resource already exists", "Duplicate", 409)
        self._store.files[(self._name, path)] = (content, self._store.tick())

    def download(self, path: str) -> bytes:
        if (self._name, path) not in self._store.files:
            raise StorageApiError("Object not found", "not_found", 404)
        return self._store.files[(self._name, path)][0]

    def list(self, path: str, options: dict[str, Any]) -> list[dict[str, Any]]:
        entries: dict[str, dict[str, Any]] = {}
        for (bucket, name), (content, created) in self._store.files.items():
            if bucket != self._name or not name.startswith(f"{path}/"):
                continue
            child, _, rest = name.removeprefix(f"{path}/").partition("/")
            if rest:  # subpasta: o Supabase devolve só o nome
                entries[child] = {"name": child, "id": None, "created_at": None, "metadata": None}
            else:
                entries[child] = {
                    "name": child,
                    "id": child,
                    "created_at": created.isoformat(),
                    "metadata": {"size": len(content)},
                }
        column = options["sortBy"]["column"]
        ordered = sorted(
            entries.values(),
            key=lambda entry: entry[column] or "",
            reverse=options["sortBy"]["order"] == "desc",
        )
        return ordered[options["offset"] : options["offset"] + options["limit"]]

    def remove(self, paths: list[str]) -> list[dict[str, str]]:
        found = [path for path in paths if self._store.files.pop((self._name, path), None)]
        return [{"name": path} for path in found]
