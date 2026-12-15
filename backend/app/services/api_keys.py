"""Chaves de API para clientes (T3.3): criar, listar, revogar e verificar.

A chave (``cpg_`` + 43 caracteres aleatórios) só é mostrada quando é criada. Na base de dados
fica o SHA-256 e um prefixo para a reconhecer. Uma chave de alta entropia não precisa de um hash
lento. A verificação guarda o resultado 60 s em memória, por isso uma chave revogada noutro
processo pode ainda funcionar durante esse tempo.
"""

import hashlib
import re
import secrets
from datetime import UTC, datetime
from typing import Any

from cachetools import TTLCache
from postgrest import SyncPostgrestClient

from backend.app.services.projects_repository import NotFoundError, run_query
from backend.app.services.supabase_rest import service_client, user_client

KEY_PREFIX = "cpg_"
KEY_BYTES = 32
KEY_PATTERN = re.compile(r"^cpg_[A-Za-z0-9_-]{43}$")
DISPLAY_PREFIX_LENGTH = 12
MAX_ACTIVE_KEYS = 10
LOOKUP_CACHE_TTL_S = 60
KEY_COLUMNS = "id,name,prefix,created_at,revoked_at"

_lookup_cache: TTLCache[str, dict[str, str] | None] = TTLCache(maxsize=1024, ttl=LOOKUP_CACHE_TTL_S)


class TooManyKeysError(Exception):
    """O utilizador já tem o número máximo de chaves ativas."""


def hash_key(key: str) -> str:
    """SHA-256 da chave, em hexadecimal (o que fica na base de dados)."""
    return hashlib.sha256(key.encode()).hexdigest()


def new_key() -> str:
    """Gera uma chave nova (``cpg_`` + 43 caracteres URL-safe)."""
    return KEY_PREFIX + secrets.token_urlsafe(KEY_BYTES)


def clear_lookup_cache() -> None:
    """Esquece as verificações guardadas (ao revogar e nos testes)."""
    _lookup_cache.clear()


def owner_of(key: str, client: SyncPostgrestClient | None = None) -> dict[str, str] | None:
    """Devolve ``{"user_id", "key_id"}`` de uma chave ativa, ou None se não existir ou foi revogada.

    Args:
        key: A chave enviada no cabeçalho ``X-API-Key``.
        client: Cliente PostgREST (testes); por omissão, o da chave secreta.
    """
    if not KEY_PATTERN.fullmatch(key):
        return None
    digest = hash_key(key)
    if digest in _lookup_cache:
        return _lookup_cache[digest]
    query = (
        (client or service_client())
        .from_("api_keys")
        .select("id,user_id")
        .eq("key_hash", digest)
        .is_("revoked_at", "null")
        .limit(1)
    )
    rows = run_query(query)
    owner = {"user_id": str(rows[0]["user_id"]), "key_id": str(rows[0]["id"])} if rows else None
    _lookup_cache[digest] = owner
    return owner


class ApiKeysRepository:
    """Chaves do utilizador do token, sujeitas à RLS de ``api_keys``."""

    def __init__(self, access_token: str, client: SyncPostgrestClient | None = None) -> None:
        """Cria o cliente PostgREST com o token do utilizador (``client`` para testes)."""
        self._client = client or user_client(access_token)

    def list_keys(self) -> list[dict[str, Any]]:
        """Todas as chaves do utilizador (ativas e revogadas), das mais recentes para as antigas."""
        query = (
            self._client.from_("api_keys")
            .select(KEY_COLUMNS)
            .order("created_at", desc=True)
            .range(0, 4 * MAX_ACTIVE_KEYS)
        )
        return run_query(query)

    def create_key(self, name: str) -> dict[str, Any]:
        """Cria uma chave e devolve-a em claro (a única vez que é visível)."""
        active = [k for k in self.list_keys() if k.get("revoked_at") is None]
        if len(active) >= MAX_ACTIVE_KEYS:
            raise TooManyKeysError
        key = new_key()
        row = {"name": name, "prefix": key[:DISPLAY_PREFIX_LENGTH], "key_hash": hash_key(key)}
        rows = run_query(self._client.from_("api_keys").insert(row))
        if not rows:
            raise NotFoundError
        return {k: rows[0].get(k) for k in KEY_COLUMNS.split(",")} | {"key": key}

    def revoke_key(self, key_id: str) -> None:
        """Revoga uma chave ativa do utilizador."""
        query = (
            self._client.from_("api_keys")
            .update({"revoked_at": datetime.now(UTC).isoformat()})
            .eq("id", key_id)
            .is_("revoked_at", "null")
        )
        if not run_query(query):
            raise NotFoundError
        clear_lookup_cache()
