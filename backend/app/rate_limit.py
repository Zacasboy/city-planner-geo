"""Limites de pedidos por utilizador autenticado (Rules: segurança; System_Architecture §4).

Usa a biblioteca ``limits`` (a mesma em que o slowapi assenta) como dependência do FastAPI, para
contar por utilizador (``sub`` do JWT) depois da autenticação, e não por IP: atrás do proxy do
Render todos os pedidos chegariam com o mesmo IP.
"""

import logging
import math
import time
from functools import lru_cache
from typing import Annotated, Any, Literal

from fastapi import Depends, HTTPException, status
from limits import RateLimitItem, parse_many, storage, strategies

from backend.app.auth import get_current_user_id
from backend.app.config import settings

logger = logging.getLogger(__name__)

Tier = Literal["default", "heavy"]


@lru_cache(maxsize=1)
def _limiter() -> strategies.MovingWindowRateLimiter:
    backend = storage.storage_from_string(settings.RATE_LIMIT_STORAGE_URI)
    return strategies.MovingWindowRateLimiter(backend)


def _items(tier: Tier) -> list[RateLimitItem]:
    spec = settings.RATE_LIMIT_HEAVY if tier == "heavy" else settings.RATE_LIMIT_DEFAULT
    return parse_many(spec)


def reset_rate_limits() -> None:
    """Esquece todas as contagens (testes e arranque)."""
    _limiter.cache_clear()


def _too_many(item: RateLimitItem, tier: Tier, user_id: str) -> HTTPException:
    reset_at, _remaining = _limiter().get_window_stats(item, tier, user_id)
    retry_after_s = max(1, math.ceil(reset_at - time.time()))
    logger.info("Rate limit %s (%s) reached", item, tier)
    return HTTPException(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        detail=f"Too many requests (limit: {item}). Try again in {retry_after_s} s.",
        headers={"Retry-After": str(retry_after_s)},
    )


def rate_limit(tier: Tier = "default") -> Any:
    """Cria uma dependência que autentica o pedido e conta-o no limite do utilizador.

    Args:
        tier: ``default`` para todas as rotas protegidas; ``heavy`` para as que chamam APIs
            externas ou fazem cálculos longos (morfologia, GBIF, floresta, BIM, PDF).

    Returns:
        Uma dependência do FastAPI que devolve 429, com ``Retry-After``, quando o limite é
        excedido.
    """

    async def check(user_id: Annotated[str, Depends(get_current_user_id)]) -> None:
        if not settings.RATE_LIMIT_ENABLED:
            return
        for item in _items(tier):
            if not _limiter().hit(item, tier, user_id):
                raise _too_many(item, tier, user_id)

    return Depends(check)
