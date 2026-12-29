"""Aplicação FastAPI principal.

T1.1: base do backend com FastAPI, configuração, logging, CORS e `/health`.
"""

import logging
import sys
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Annotated, Any

from fastapi import Depends, FastAPI, Request, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from starlette.exceptions import HTTPException as StarletteHTTPException

from backend.app.api import (
    api_keys,
    bim,
    calibrations,
    export,
    materials,
    morphology,
    projects,
    regional_data,
    reports,
)
from backend.app.auth import get_current_user
from backend.app.config import settings
from backend.app.observability import init_sentry
from backend.app.openapi_docs import (
    API_DESCRIPTION,
    AUTH_ERRORS,
    COMMON_ERRORS,
    EXTERNAL_ERRORS,
    OPENAPI_TAGS,
    error_responses,
)
from backend.app.rate_limit import rate_limit
from backend.app.services.ecology_service import router as ecology_router
from backend.app.services.forest_service import router as forest_router
from backend.app.services.geo_service import router as geo_router
from backend.app.services.land_cover_service import router as land_cover_router
from backend.app.services.orchestration_service import router as orchestration_router
from backend.app.services.structural_reuse import router as structural_reuse_router
from backend.app.services.structural_service import router as structural_router

logging.basicConfig(
    level=getattr(logging, settings.LOG_LEVEL),
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)

logger = logging.getLogger(__name__)

UNKNOWN_REQUEST_ID = "N/A"
SERVER_ERROR_MIN = 500

init_sentry(settings)


def _request_id(request: Request) -> str | None:
    return getattr(request.state, "request_id", None)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Regista o arranque e o encerramento da aplicação."""
    logger.info("Starting %s...", settings.APP_NAME)
    logger.info("Environment: %s", "DEBUG" if settings.DEBUG else "PRODUCTION")
    yield
    logger.info("Shutting down %s...", settings.APP_NAME)


# Create FastAPI app
app = FastAPI(
    title=settings.APP_NAME,
    description=API_DESCRIPTION,
    version=settings.APP_VERSION,
    openapi_tags=OPENAPI_TAGS,
    license_info={"name": "MIT", "identifier": "MIT"},
    responses=error_responses(status.HTTP_500_INTERNAL_SERVER_ERROR),
    debug=settings.DEBUG,
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/api/v1/openapi.json",
    lifespan=lifespan,
)


@app.middleware("http")
async def add_request_id(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    """Associa um identificador único a cada pedido, para rastreio."""
    request_id = str(uuid.uuid4())
    request.state.request_id = request_id
    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    return response


@app.middleware("http")
async def log_requests(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    """Regista método, caminho, estado e duração de cada pedido."""
    start_time = datetime.now()
    response = await call_next(request)
    process_time = (datetime.now() - start_time).total_seconds()
    logger.info(
        f"{request.method} {request.url.path} - "
        f"Status: {response.status_code} - "
        f"Process time: {process_time:.3f}s - "
        f"Request ID: {_request_id(request) or UNKNOWN_REQUEST_ID}"
    )
    return response


app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.BACKEND_CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    """Devolve erros HTTP no formato `{"error": {...}}`.

    Um erro 4xx é do cliente e fica em aviso; só um 5xx é erro e chega ao Sentry.
    """
    level = logging.ERROR if exc.status_code >= SERVER_ERROR_MIN else logging.WARNING
    logger.log(
        level,
        "HTTP %s: %s - Request ID: %s",
        exc.status_code,
        exc.detail,
        _request_id(request) or UNKNOWN_REQUEST_ID,
    )
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": {
                "code": exc.status_code,
                "message": exc.detail,
                "request_id": _request_id(request),
            }
        },
        headers=getattr(exc, "headers", None),
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    """Devolve erros de validação no formato `{"error": {...}}`.

    Um ``ValueError`` levantado num validador fica em ``ctx`` e não é JSON; passa a texto.
    O log guarda só o local e a mensagem de cada erro, não os valores enviados (Rules R8).
    """
    details = jsonable_encoder(exc.errors(), custom_encoder={Exception: str})
    logger.error(
        "Validation error: %s - Request ID: %s",
        [(error.get("loc"), error.get("msg")) for error in details],
        _request_id(request) or UNKNOWN_REQUEST_ID,
    )
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        content={
            "error": {
                "code": status.HTTP_422_UNPROCESSABLE_CONTENT,
                "message": "Validation error",
                "details": details,
                "request_id": _request_id(request),
            }
        },
    )


@app.exception_handler(Exception)
async def general_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Esconde detalhes internos de erros não tratados."""
    logger.error(
        "Unhandled exception: %s - Request ID: %s",
        exc,
        _request_id(request) or UNKNOWN_REQUEST_ID,
        exc_info=True,
    )
    request_id = _request_id(request)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={
            "error": {
                "code": status.HTTP_500_INTERNAL_SERVER_ERROR,
                "message": "Internal server error",
                "request_id": request_id,
            }
        },
        headers={"X-Request-ID": request_id} if request_id else None,
    )


# Health check endpoint
@app.get("/health", tags=["health"], summary="Service health")
async def health_check() -> dict[str, str]:
    """Verifica se a API está a responder."""
    return {
        "status": "healthy",
        "service": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "timestamp": datetime.now().isoformat(),
        "environment": "DEBUG" if settings.DEBUG else "PRODUCTION",
    }


# Root endpoint
@app.head("/", include_in_schema=False)
@app.head("/health", include_in_schema=False)
async def head_check() -> Response:
    """Responde a ``HEAD`` em ``/`` e ``/health``, usado pelas verificações do Render."""
    return Response(status_code=status.HTTP_200_OK)


@app.get("/", tags=["root"], summary="API information")
async def root() -> dict[str, str]:
    """Devolve informação básica da API."""
    return {
        "message": f"Welcome to {settings.APP_NAME}",
        "version": settings.APP_VERSION,
        "docs": "/docs",
        "health": "/health",
        "api_v1": "/api/v1",
    }


# Autenticação e limite por utilizador; HEAVY soma um limite mais baixo às rotas caras.
PROTECTED = [rate_limit()]
HEAVY = [*PROTECTED, rate_limit("heavy")]
AUTH = error_responses(*AUTH_ERRORS, *COMMON_ERRORS)
EXTERNAL = error_responses(*AUTH_ERRORS, *COMMON_ERRORS, *EXTERNAL_ERRORS)
BAD_INPUT = error_responses(status.HTTP_400_BAD_REQUEST)

app.include_router(
    geo_router, prefix="/geo", tags=["geo"], dependencies=PROTECTED, responses=AUTH | BAD_INPUT
)
app.include_router(
    ecology_router, prefix="/ecology", tags=["ecology"], dependencies=HEAVY, responses=EXTERNAL
)
app.include_router(
    land_cover_router, prefix="/ecology", tags=["ecology"], dependencies=HEAVY, responses=EXTERNAL
)
app.include_router(
    forest_router, prefix="/forest", tags=["forest"], dependencies=HEAVY, responses=EXTERNAL
)
for router in (structural_router, structural_reuse_router):
    app.include_router(
        router,
        prefix="/structural",
        tags=["structural"],
        dependencies=PROTECTED,
        responses=AUTH,
    )
app.include_router(
    morphology.router,
    dependencies=HEAVY,
    responses=EXTERNAL | BAD_INPUT | error_responses(status.HTTP_404_NOT_FOUND),
)
app.include_router(
    calibrations.router,
    dependencies=PROTECTED,
    responses=EXTERNAL | error_responses(status.HTTP_404_NOT_FOUND),
)
app.include_router(
    materials.router,
    prefix="/materials",
    tags=["materials"],
    dependencies=PROTECTED,
    responses=AUTH,
)
app.include_router(
    bim.router,
    prefix="/bim",
    tags=["bim"],
    dependencies=HEAVY,
    responses=AUTH | error_responses(status.HTTP_413_CONTENT_TOO_LARGE),
)
app.include_router(
    export.router, dependencies=HEAVY, responses=AUTH | error_responses(status.HTTP_400_BAD_REQUEST)
)
app.include_router(
    api_keys.router,
    dependencies=PROTECTED,
    responses=AUTH | error_responses(status.HTTP_404_NOT_FOUND, status.HTTP_409_CONFLICT),
)
app.include_router(
    projects.router,
    dependencies=PROTECTED,
    responses=AUTH | error_responses(status.HTTP_400_BAD_REQUEST, status.HTTP_404_NOT_FOUND),
)
app.include_router(
    regional_data.router,
    dependencies=PROTECTED,
    responses=AUTH | error_responses(status.HTTP_404_NOT_FOUND, status.HTTP_413_CONTENT_TOO_LARGE),
)
app.include_router(
    reports.router,
    dependencies=PROTECTED,
    responses=AUTH | error_responses(status.HTTP_404_NOT_FOUND),
)
app.include_router(
    orchestration_router,
    prefix="/orchestration",
    tags=["orchestration"],
    dependencies=PROTECTED,
    responses=AUTH | error_responses(status.HTTP_404_NOT_FOUND),
)


@app.get(
    "/protected",
    tags=["auth"],
    summary="Check the session token",
    responses=error_responses(*AUTH_ERRORS),
)
async def protected_route(
    current_user: Annotated[dict[str, Any], Depends(get_current_user)],
) -> dict[str, Any]:
    """Rota de exemplo protegida por JWT; devolve o utilizador do token."""
    return {
        "message": f"Hello, {current_user.get('email', 'user')}!",
        "user_id": current_user.get("sub"),
        "authenticated": True,
    }
