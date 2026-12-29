"""Metadados da documentação OpenAPI: descrição, grupos, erros e exemplos de pedidos."""

from typing import Any

from fastapi import status
from pydantic import BaseModel, Field

API_DESCRIPTION = """\
API do Sistema de Planeamento de Cidades Geolocalizadas: contexto ecológico, regime florestal,
morfologia urbana, cálculo de vigas, materiais e quantidades IFC para uma área desenhada no mapa.

**Autenticação.** Todos os endpoints, exceto `/health` e `/`, exigem
`Authorization: Bearer <access_token>`, o JWT de uma sessão Supabase Auth.

**Convenções.**
- Coordenadas em WGS84 (EPSG:4326), na ordem `[longitude, latitude]` do GeoJSON.
- Áreas em m² e comprimentos em m; o frontend converte para hectares quando é útil.
- Os polígonos são validados e reparados antes da análise; áreas grandes podem ser recusadas.

**Erros.** Todos os erros têm a forma `{"error": {"code", "message", "request_id"}}`.
O `request_id` também vem no cabeçalho `X-Request-ID` e serve para encontrar o pedido nos logs.

**Dados externos.** GBIF, ESA WorldCover, OpenBuildingMap, GlobalBuildingAtlas e ÖKOBAUDAT têm
licenças próprias, indicadas nas respostas. A licença da camada do regime florestal da DGT ainda
não está confirmada: ver o aviso na resposta de `/forest/overlap` antes de redistribuir os dados.
Os resultados são de apoio à decisão e não substituem pareceres ou projetos oficiais.
"""

OPENAPI_TAGS: list[dict[str, str]] = [
    {"name": "health", "description": "Estado do serviço, sem autenticação."},
    {"name": "root", "description": "Informação básica da API, sem autenticação."},
    {"name": "auth", "description": "Verificação do token de sessão."},
    {"name": "geo", "description": "Validação de geometrias e conversão WGS84 ↔ PT-TM06."},
    {"name": "ecology", "description": "Espécies (GBIF) e cobertura do solo (ESA WorldCover)."},
    {"name": "forest", "description": "Sobreposição com o regime florestal (DGT)."},
    {"name": "structural", "description": "Análise de vigas e triagem de perfis usados."},
    {
        "name": "morphology",
        "description": "Edifícios, métricas e tipologia (OpenBuildingMap e GlobalBuildingAtlas).",
    },
    {"name": "materials", "description": "Catálogo de materiais com carbono A1-A3 (ÖKOBAUDAT)."},
    {"name": "bim", "description": "Quantidades de um modelo IFC (IfcOpenShell)."},
    {"name": "export", "description": "Camadas para QGIS/ArcGIS: GeoJSON, GeoPackage, Shapefile."},
    {"name": "api-keys", "description": "Chaves de API para clientes (cabeçalho X-API-Key)."},
    {"name": "projects", "description": "Projetos e áreas guardadas (Supabase, com RLS)."},
    {"name": "regional-data", "description": "Alturas de edifícios medidas pelo utilizador (CSV)."},
    {"name": "calibrations", "description": "Adaptação regional das alturas estimadas."},
    {"name": "reports", "description": "Relatórios PDF guardados no Supabase Storage."},
    {"name": "orchestration", "description": "Tarefas longas em segundo plano (Celery)."},
]

_ERROR_DESCRIPTIONS: dict[int, str] = {
    status.HTTP_400_BAD_REQUEST: "Pedido inválido, por exemplo uma geometria fora do suportado",
    status.HTTP_401_UNAUTHORIZED: "Token em falta, inválido ou expirado",
    status.HTTP_404_NOT_FOUND: "Recurso não encontrado ou de outro utilizador",
    status.HTTP_409_CONFLICT: "Conflito com o estado atual, por exemplo limite de chaves ativas",
    status.HTTP_413_CONTENT_TOO_LARGE: "Ficheiro acima do limite",
    status.HTTP_422_UNPROCESSABLE_CONTENT: "Corpo ou parâmetros que não respeitam o esquema",
    status.HTTP_429_TOO_MANY_REQUESTS: "Limite de pedidos do utilizador excedido; ver Retry-After",
    status.HTTP_500_INTERNAL_SERVER_ERROR: "Erro interno; os detalhes ficam só nos logs",
    status.HTTP_502_BAD_GATEWAY: "O serviço externo respondeu com erro",
    status.HTTP_503_SERVICE_UNAVAILABLE: "O serviço externo ou a validação do token não responde",
    status.HTTP_504_GATEWAY_TIMEOUT: "O serviço externo excedeu o tempo limite",
}

AUTH_ERRORS = (
    status.HTTP_401_UNAUTHORIZED,
    status.HTTP_429_TOO_MANY_REQUESTS,
    status.HTTP_503_SERVICE_UNAVAILABLE,
)
EXTERNAL_ERRORS = (
    status.HTTP_502_BAD_GATEWAY,
    status.HTTP_503_SERVICE_UNAVAILABLE,
    status.HTTP_504_GATEWAY_TIMEOUT,
)
COMMON_ERRORS = (status.HTTP_422_UNPROCESSABLE_CONTENT, status.HTTP_500_INTERNAL_SERVER_ERROR)

# Lote pequeno na Baixa de Lisboa, usado nos exemplos de pedidos.
EXAMPLE_POLYGON: dict[str, Any] = {
    "type": "Polygon",
    "coordinates": [
        [
            [-9.1400, 38.7100],
            [-9.1380, 38.7100],
            [-9.1380, 38.7115],
            [-9.1400, 38.7115],
            [-9.1400, 38.7100],
        ]
    ],
}


class ErrorBody(BaseModel):
    """Conteúdo de um erro da API."""

    code: int = Field(..., description="HTTP status code")
    message: Any = Field(..., description="Human-readable message")
    request_id: str | None = Field(default=None, description="Same as the X-Request-ID header")
    details: list[dict[str, Any]] | None = Field(
        default=None, description="Field errors, only for 422"
    )


class ErrorResponse(BaseModel):
    """Formato comum de todos os erros."""

    error: ErrorBody


def error_responses(*codes: int) -> dict[int | str, dict[str, Any]]:
    """Devolve as respostas de erro documentadas para os códigos indicados."""
    return {
        code: {"model": ErrorResponse, "description": _ERROR_DESCRIPTIONS[code]} for code in codes
    }
