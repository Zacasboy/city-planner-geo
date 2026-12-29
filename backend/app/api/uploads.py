"""Leitura de ficheiros enviados no corpo do pedido, com limite de tamanho."""

from fastapi import HTTPException, Request, status


async def read_limited_body(request: Request, max_bytes: int, message: str) -> bytes:
    """Lê o corpo do pedido e para assim que passar o limite.

    Args:
        request: Pedido com o ficheiro no corpo.
        max_bytes: Tamanho máximo aceite.
        message: Texto do erro 413.

    Raises:
        HTTPException: 413 se o corpo (declarado ou real) exceder ``max_bytes``.
    """
    declared = request.headers.get("content-length")
    if declared is not None and declared.isdigit() and int(declared) > max_bytes:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, detail=message)
    body = b""
    async for chunk in request.stream():
        body += chunk
        if len(body) > max_bytes:
            raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, detail=message)
    return body
