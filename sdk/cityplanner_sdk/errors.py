"""Erros do SDK."""


class CityPlannerError(Exception):
    """A API respondeu com um erro (4xx ou 5xx).

    Attributes:
        status_code: Código HTTP.
        message: Mensagem da API (campo ``error.message``).
        request_id: Identificador do pedido, para pedir ajuda (cabeçalho ``X-Request-ID``).
        retry_after_s: Segundos a esperar, quando a API os indica (por exemplo em 429).
    """

    def __init__(
        self,
        status_code: int,
        message: str,
        request_id: str | None = None,
        retry_after_s: int | None = None,
    ) -> None:
        """Guarda os dados do erro e compõe a mensagem."""
        super().__init__(f"HTTP {status_code}: {message}")
        self.status_code = status_code
        self.message = message
        self.request_id = request_id
        self.retry_after_s = retry_after_s
