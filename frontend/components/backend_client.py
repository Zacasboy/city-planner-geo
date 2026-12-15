"""Pedidos ao backend (POST, GET e ficheiros) com o token da sessão e erros uniformes."""

import logging
from typing import Any

import requests

from frontend.components.settings import REQUEST_TIMEOUT_S, auth_headers, backend_url

HTTP_OK = 200
HTTP_NO_CONTENT = 204
HTTP_REDIRECT = 300
HTTP_UNAUTHORIZED = 401
UPLOAD_TIMEOUT_S = 120
UNREACHABLE = "Could not reach the backend. Please try again later."
TIMED_OUT = (
    "The backend took too long to answer. A large file may still be processing; "
    "wait a moment and try again, or use a smaller model."
)
INVALID_RESPONSE = "Backend error: the response was not valid JSON."

logger = logging.getLogger(__name__)


def _error_message(response: requests.Response) -> str:
    if response.status_code == HTTP_UNAUTHORIZED:
        return "Session expired or not logged in. Please log in again."
    try:
        detail = response.json()["error"]["message"]
    except (ValueError, KeyError, TypeError):
        detail = "unexpected response"
    return f"Backend error {response.status_code}: {detail}"


def _failure(path: str, error: requests.RequestException) -> tuple[None, str]:
    logger.warning("Backend request to %s failed: %r", path, error)
    return None, TIMED_OUT if isinstance(error, requests.Timeout) else UNREACHABLE


def _result(response: requests.Response) -> tuple[dict[str, Any] | None, str]:
    if not HTTP_OK <= response.status_code < HTTP_REDIRECT:
        return None, _error_message(response)
    if response.status_code == HTTP_NO_CONTENT:
        return {}, ""
    try:
        result: dict[str, Any] = response.json()
    except ValueError:
        return None, INVALID_RESPONSE
    return result, ""


def post_json(path: str, payload: dict[str, Any]) -> tuple[dict[str, Any] | None, str]:
    """Envia um pedido POST autenticado ao backend.

    Args:
        path: Caminho da rota, por exemplo `/forest/overlap`.
        payload: Corpo JSON do pedido.

    Returns:
        Um par (resposta, mensagem_de_erro); a mensagem é vazia se o pedido tiver sucesso.
    """
    try:
        response = requests.post(
            f"{backend_url()}{path}",
            json=payload,
            headers=auth_headers(),
            timeout=REQUEST_TIMEOUT_S,
        )
    except requests.RequestException as error:
        return _failure(path, error)
    return _result(response)


def get_json(path: str, params: dict[str, Any] | None = None) -> tuple[dict[str, Any] | None, str]:
    """Envia um pedido GET autenticado ao backend.

    Args:
        path: Caminho da rota, por exemplo `/materials/suggest`.
        params: Parâmetros da query (listas repetem o parâmetro).

    Returns:
        Um par (resposta, mensagem_de_erro); a mensagem é vazia se o pedido tiver sucesso.
    """
    try:
        response = requests.get(
            f"{backend_url()}{path}",
            params=params,
            headers=auth_headers(),
            timeout=REQUEST_TIMEOUT_S,
        )
    except requests.RequestException as error:
        return _failure(path, error)
    return _result(response)


def post_bytes(
    path: str, content: bytes, params: dict[str, Any] | None = None
) -> tuple[dict[str, Any] | None, str]:
    """Envia um ficheiro como corpo bruto (`application/octet-stream`) ao backend.

    Args:
        path: Caminho da rota, por exemplo `/bim/quantities`.
        content: Conteúdo do ficheiro.
        params: Parâmetros da query.

    Returns:
        Um par (resposta, mensagem_de_erro); a mensagem é vazia se o pedido tiver sucesso.
    """
    try:
        response = requests.post(
            f"{backend_url()}{path}",
            data=content,
            params=params,
            headers={"Content-Type": "application/octet-stream"} | auth_headers(),
            timeout=UPLOAD_TIMEOUT_S,
        )
    except requests.RequestException as error:
        return _failure(path, error)
    return _result(response)


def post_for_file(
    path: str, payload: dict[str, Any], params: dict[str, Any] | None = None
) -> tuple[tuple[bytes, str] | None, str]:
    """Envia um pedido POST autenticado cuja resposta é um ficheiro (por exemplo `/export/gpkg`).

    Args:
        path: Caminho da rota.
        payload: Corpo JSON do pedido.
        params: Parâmetros da query.

    Returns:
        Um par ((conteúdo, nome_do_ficheiro), mensagem_de_erro); a mensagem é vazia se o
        pedido tiver sucesso. O nome vem do cabeçalho `Content-Disposition`.
    """
    try:
        response = requests.post(
            f"{backend_url()}{path}",
            json=payload,
            params=params,
            headers=auth_headers(),
            timeout=UPLOAD_TIMEOUT_S,
        )
    except requests.RequestException as error:
        return _failure(path, error)
    if response.status_code != HTTP_OK:
        return None, _error_message(response)
    disposition = response.headers.get("Content-Disposition", "")
    filename = disposition.split("filename=")[-1].strip('"') if "filename=" in disposition else ""
    return (response.content, filename or "export"), ""


def delete_request(path: str) -> tuple[dict[str, Any] | None, str]:
    """Envia um pedido DELETE autenticado ao backend.

    Args:
        path: Caminho do recurso, por exemplo `/projects/<id>`.

    Returns:
        Um par (resposta, mensagem_de_erro); com 204 a resposta é um dicionário vazio.
    """
    try:
        response = requests.delete(
            f"{backend_url()}{path}", headers=auth_headers(), timeout=REQUEST_TIMEOUT_S
        )
    except requests.RequestException as error:
        return _failure(path, error)
    return _result(response)
