"""Clientes PostgREST do Supabase: com o JWT do utilizador (RLS) ou com a chave secreta."""

from functools import lru_cache

from postgrest import SyncPostgrestClient

from backend.app.config import settings

HTTP_TIMEOUT_S = 30
NEW_KEY_PREFIX = "sb_"


def _rest_url() -> str:
    return f"{settings.SUPABASE_URL.rstrip('/')}/rest/v1"


def user_client(access_token: str) -> SyncPostgrestClient:
    """Cliente que age como o utilizador do token: a RLS decide o que vê e altera."""
    headers = {
        "apikey": settings.SUPABASE_PUBLISHABLE_KEY,
        "Authorization": f"Bearer {access_token}",
    }
    return SyncPostgrestClient(_rest_url(), headers=headers, timeout=HTTP_TIMEOUT_S)


@lru_cache(maxsize=1)
def service_client() -> SyncPostgrestClient:
    """Cliente com a chave secreta (ignora a RLS); só para procurar chaves de API pelo hash.

    As chaves novas (``sb_secret_...``) não são JWT e vão só no cabeçalho ``apikey``; as
    antigas (``service_role``, um JWT) vão também em ``Authorization``.
    """
    secret = settings.SUPABASE_SECRET_KEY
    headers = {"apikey": secret}
    if not secret.startswith(NEW_KEY_PREFIX):
        headers["Authorization"] = f"Bearer {secret}"
    return SyncPostgrestClient(_rest_url(), headers=headers, timeout=HTTP_TIMEOUT_S)
