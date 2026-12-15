"""PostgREST em memória para os testes: imita os filtros usados e a RLS por utilizador."""

import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any

from postgrest.exceptions import APIError
from shapely import wkb, wkt

OWNED_BY_USER = ("projects", "api_keys")


TABLES: dict[str, list[dict[str, Any]]] = {}


class FakeQuery:
    """Imita a cadeia `from_().select().eq().is_().order().range().execute()`."""

    def __init__(self, table: str, user: str | None) -> None:
        self.table, self.user = table, user
        self.filters: list[Callable[[dict[str, Any]], bool]] = []
        self.action: tuple[str, Any] = ("select", None)
        self.window: tuple[int, int] | None = None
        self.sort: tuple[str, bool] | None = None

    def select(self, _columns: str) -> "FakeQuery":
        return self

    def insert(self, row: dict[str, Any]) -> "FakeQuery":
        self.action = ("insert", row)
        return self

    def update(self, changes: dict[str, Any]) -> "FakeQuery":
        self.action = ("update", changes)
        return self

    def eq(self, column: str, value: str) -> "FakeQuery":
        self.filters.append(lambda row: str(row.get(column)) == value)
        return self

    def is_(self, column: str, _null: str) -> "FakeQuery":
        self.filters.append(lambda row: row.get(column) is None)
        return self

    def order(self, column: str, desc: bool) -> "FakeQuery":
        self.sort = (column, desc)
        return self

    def limit(self, count: int) -> "FakeQuery":
        self.window = (0, count - 1)
        return self

    def range(self, start: int, end: int) -> "FakeQuery":
        self.window = (start, end)
        return self

    def _visible(self) -> list[dict[str, Any]]:
        rows = [r for r in TABLES.setdefault(self.table, []) if self._owned(r)]
        return [r for r in rows if all(f(r) for f in self.filters)]

    def _owned(self, row: dict[str, Any]) -> bool:
        if self.user is None:  # chave secreta: sem RLS
            return True
        if self.table in OWNED_BY_USER:
            return bool(row["user_id"] == self.user)
        owner = next(p for p in TABLES["projects"] if str(p["id"]) == str(row["project_id"]))
        return bool(owner["user_id"] == self.user)

    def execute(self) -> SimpleNamespace:
        kind, payload = self.action
        now = datetime.now(UTC).isoformat()
        if kind == "insert":
            row = {
                "id": str(uuid.uuid4()),
                "created_at": now,
                "updated_at": now,
                "deleted_at": None,
            }
            row |= payload | ({"user_id": self.user} if self.table in OWNED_BY_USER else {})
            if self.table == "analysis_areas" and not self._owned(row):
                raise APIError({"code": "42501", "message": "RLS"})
            if "geom" in row:
                row["geom"] = wkb.dumps(shape_from_ewkt(row["geom"]), hex=True, srid=4326)
            TABLES[self.table].append(row)
            return SimpleNamespace(data=[row])
        rows = self._visible()
        if kind == "update":
            for row in rows:
                row.update(payload | {"updated_at": now})
            return SimpleNamespace(data=rows)
        if self.sort:
            rows = sorted(rows, key=lambda r: r[self.sort[0]], reverse=self.sort[1])
        start, end = self.window or (0, len(rows))
        return SimpleNamespace(data=rows[start : end + 1])


def shape_from_ewkt(ewkt: str) -> Any:
    return wkt.loads(ewkt.split(";", 1)[1])


class FakeClient:
    """Cliente de um utilizador; ``user=None`` imita a chave secreta (vê tudo)."""

    def __init__(self, user: str | None) -> None:
        self.user = user

    def from_(self, table: str) -> FakeQuery:
        return FakeQuery(table, self.user)
