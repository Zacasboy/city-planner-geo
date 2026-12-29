"""Relatório de erros do frontend para o Sentry (T0.6).

O Streamlit apanha as exceções das páginas e mostra-as no ecrã, por isso o Sentry não as vê
sozinho: `app.py` corre a página dentro de `report_errors`, que as envia e volta a levantá-las.
Sem `SENTRY_DSN` nada é enviado.
"""

import logging
from collections.abc import Callable

import sentry_sdk

from frontend.components.settings import get_setting

logger = logging.getLogger(__name__)

RELEASE_NAME = "City Planner Geo Frontend"
DEFAULT_ENVIRONMENT = "production"
COMPONENT_TAG_NAME = "component"
COMPONENT_TAG = "frontend"
STARTUP_MESSAGE = "Frontend started"


def init_sentry(version: str) -> bool:
    """Liga o Sentry uma vez por processo, se `SENTRY_DSN` estiver definido.

    Ao ligar envia uma mensagem informativa: sem ela, o Sentry só mostraria que o DSN está
    certo quando uma página falhasse.

    Não envia dados pessoais nem o conteúdo dos pedidos (Rules R8).

    Args:
        version: Versão da aplicação, usada no nome da release.

    Returns:
        True se o Sentry está ativo, False se não há DSN.
    """
    if sentry_sdk.is_initialized():
        return True
    dsn = get_setting("SENTRY_DSN")
    if not dsn:
        return False
    environment = get_setting("SENTRY_ENVIRONMENT", DEFAULT_ENVIRONMENT)
    sentry_sdk.init(
        dsn=dsn,
        environment=environment,
        release=f"{RELEASE_NAME}@{version}",
        send_default_pii=False,
        max_request_body_size="never",
    )
    # Global: cada sessão do Streamlit corre numa thread própria, que não herda as etiquetas desta
    sentry_sdk.get_global_scope().set_tag(COMPONENT_TAG_NAME, COMPONENT_TAG)
    sentry_sdk.capture_message(STARTUP_MESSAGE, level="info")
    logger.info("Sentry enabled in the frontend (environment=%s)", environment)
    return True


def report_errors(run_page: Callable[[], None]) -> None:
    """Corre a página; um erro inesperado vai para o Sentry e continua a aparecer no ecrã.

    As exceções de controlo do Streamlit (`st.rerun`, `st.stop`, `st.switch_page`) derivam de
    `BaseException` e passam sem ser reportadas.

    Args:
        run_page: Função que desenha a página atual, normalmente `navigation.run`.
    """
    try:
        run_page()
    except Exception as error:
        sentry_sdk.capture_exception(error)
        raise
