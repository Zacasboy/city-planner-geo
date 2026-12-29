"""Sentry no frontend: ligado só com DSN e sem engolir os erros das páginas."""

from collections.abc import Iterator
from threading import Thread
from typing import Any
from unittest.mock import MagicMock

import pytest
import sentry_sdk

from frontend.components import observability


@pytest.fixture
def fake_sentry(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    sentry = MagicMock()
    sentry.is_initialized.return_value = False
    monkeypatch.setattr(observability, "sentry_sdk", sentry)
    return sentry


def _settings(monkeypatch: pytest.MonkeyPatch, values: dict[str, str]) -> None:
    def get_setting(name: str, default: str = "") -> str:
        return values.get(name, default)

    monkeypatch.setattr(observability, "get_setting", get_setting)


@pytest.fixture
def sent_events(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[Any]]:
    """SDK verdadeiro, com os eventos guardados em memória em vez de enviados."""
    events: list[Any] = []
    real_init = sentry_sdk.init

    def init_in_memory(**options: Any) -> None:
        def keep(event: Any, hint: Any) -> None:
            events.append(event)

        real_init(**options, before_send=keep)

    global_scope = sentry_sdk.get_global_scope()
    previous_client = global_scope.client
    monkeypatch.setattr(sentry_sdk, "init", init_in_memory)
    yield events
    global_scope.remove_tag(observability.COMPONENT_TAG_NAME)
    global_scope.set_client(previous_client)


def test_without_dsn_sentry_stays_off(
    fake_sentry: MagicMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    _settings(monkeypatch, {})
    assert observability.init_sentry("1.2.0") is False
    fake_sentry.init.assert_not_called()
    fake_sentry.capture_message.assert_not_called()


def test_with_dsn_sentry_starts_without_personal_data(
    fake_sentry: MagicMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    _settings(monkeypatch, {"SENTRY_DSN": "https://key@sentry.example/1"})
    assert observability.init_sentry("1.2.0") is True
    kwargs: dict[str, Any] = fake_sentry.init.call_args.kwargs
    assert kwargs["send_default_pii"] is False
    assert kwargs["environment"] == "production"
    assert kwargs["release"] == "City Planner Geo Frontend@1.2.0"
    fake_sentry.capture_message.assert_called_once_with("Frontend started", level="info")


def test_sentry_is_started_only_once(
    fake_sentry: MagicMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake_sentry.is_initialized.return_value = True
    _settings(monkeypatch, {"SENTRY_DSN": "https://key@sentry.example/1"})
    assert observability.init_sentry("1.2.0") is True
    fake_sentry.init.assert_not_called()
    fake_sentry.capture_message.assert_not_called()


def test_page_errors_are_reported_and_still_raised(fake_sentry: MagicMock) -> None:
    def broken_page() -> None:
        raise ValueError("boom")

    with pytest.raises(ValueError, match="boom"):
        observability.report_errors(broken_page)
    fake_sentry.capture_exception.assert_called_once()


def test_streamlit_control_flow_is_not_reported(fake_sentry: MagicMock) -> None:
    from streamlit.runtime.scriptrunner_utils.exceptions import StopException

    def stopping_page() -> None:
        raise StopException()

    with pytest.raises(StopException):
        observability.report_errors(stopping_page)
    fake_sentry.capture_exception.assert_not_called()


def test_every_session_thread_has_the_component_tag(
    sent_events: list[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    _settings(monkeypatch, {"SENTRY_DSN": "https://key@sentry.example/1"})

    def broken_page() -> None:
        raise ValueError("boom")

    def later_session() -> None:
        with pytest.raises(ValueError, match="boom"):
            observability.report_errors(broken_page)

    # O Streamlit corre cada sessão na sua thread; só a primeira liga o Sentry
    for session in (lambda: observability.init_sentry("1.2.0"), later_session):
        thread = Thread(target=session)
        thread.start()
        thread.join()

    assert [event["tags"] for event in sent_events] == [{"component": "frontend"}] * 2
