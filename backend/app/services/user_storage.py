"""Ficheiros privados de cada utilizador no Supabase Storage.

Usa a chave secreta, por isso a posse é garantida aqui: todos os caminhos começam pelo
``user_id`` já validado (`auth.get_current_user_id`).
"""

from functools import lru_cache
from typing import Any

from storage3.exceptions import StorageApiError

from backend.app.config import settings
from supabase import Client

NOT_FOUND_STATUS = "404"


class StoredFileNotFoundError(Exception):
    """O ficheiro não existe ou é de outro utilizador."""


@lru_cache(maxsize=1)
def storage_client() -> Client:
    """Cliente do Supabase com a chave secreta (criado só quando é preciso)."""
    return Client(settings.SUPABASE_URL, settings.SUPABASE_SECRET_KEY)


class UserStorage:
    """Uma pasta (``<user_id>/<folder>``) de um bucket privado."""

    def __init__(self, bucket: str, user_id: str, folder: str) -> None:
        """Define o bucket, o dono e a pasta."""
        self._bucket = bucket
        self._root = f"{user_id}/{folder}"

    def _files(self) -> Any:
        return storage_client().storage.from_(self._bucket)

    def save(self, name: str, content: bytes, content_type: str) -> None:
        """Guarda um ficheiro novo; nunca substitui um existente."""
        options = {"content-type": content_type, "upsert": "false"}
        self._files().upload(f"{self._root}/{name}", content, options)

    def read(self, name: str) -> bytes:
        """Lê um ficheiro.

        Raises:
            StoredFileNotFoundError: Se não existir na pasta do utilizador.
        """
        try:
            content: bytes = self._files().download(f"{self._root}/{name}")
        except StorageApiError as error:
            if str(error.status) == NOT_FOUND_STATUS or "not found" in str(error).lower():
                raise StoredFileNotFoundError(name) from error
            raise
        return content

    def entries(
        self, limit: int, offset: int = 0, subfolder: str = "", sort_by: str = "created_at"
    ) -> list[dict[str, Any]]:
        """Entradas da pasta (ou de uma subpasta), por ordem decrescente de ``sort_by``."""
        path = f"{self._root}/{subfolder}".rstrip("/")
        order = {"column": sort_by, "order": "desc"}
        options = {"limit": limit, "offset": offset, "sortBy": order}
        found: list[dict[str, Any]] = self._files().list(path, options)
        return found

    def delete(self, name: str) -> None:
        """Apaga um ficheiro.

        Raises:
            StoredFileNotFoundError: Se não existir na pasta do utilizador.
        """
        if not self._files().remove([f"{self._root}/{name}"]):
            raise StoredFileNotFoundError(name)
