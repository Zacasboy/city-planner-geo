"""Pedidos ao backend (POST, GET e ficheiros) com o token da sessão e erros uniformes."""

from typing import Any

import requests

from frontend.components.settings import REQUEST_TIMEOUT_S, auth_headers, backend_url

HTTP_OK = 200
HTTP_UNAUTHORIZED = 401
UPLOAD_TIMEOUT_S = 120
UNREACHABLE = "Could not reach the backend. Please try again later."


def _error_message(response: requests.Response) -> str:
    if response.status_code == HTTP_UNAUTHORIZED:
        return "Session expired or not logged in. Please log in again."
    try:
        detail = response.json()["error"]["message"]
    except (ValueError, KeyError, TypeError):
        detail = "unexpected response"
    return f"Backend error {response.status_code}: {detail}"


def _result(response: requests.Response) -> tuple[dict[str, Any] | None, str]:
    if response.status_code != HTTP_OK:
        return None, _error_message(response)
    result: dict[str, Any] = response.json()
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
    except requests.RequestException:
        return None, UNREACHABLE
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
    except requests.RequestException:
        return None, UNREACHABLE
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
    except requests.RequestException:
        return None, UNREACHABLE
    return _result(response)
