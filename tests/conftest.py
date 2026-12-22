from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from http import HTTPStatus
from uuid import uuid4

import pytest

from src.api_client import PumpApiClient
from src.constants import GLUCOSE_UNIT, LOW_CRITICAL_GLUCOSE
from src.models import (
    Alert,
    BolusStatus,
    PumpStateResponse,
    SettingsResponse,
    TelemetryRequest,
    alerts_adapter,
)


@pytest.fixture
def api_client() -> Iterator[PumpApiClient]:
    client = PumpApiClient()
    try:
        yield client
    finally:
        client.close()


def _new_pump_id() -> str:
    return f"test-{uuid4().hex}"


@pytest.fixture
def pump_id() -> str:
    return _new_pump_id()


@pytest.fixture
def second_pump_id() -> str:
    return _new_pump_id()


@pytest.fixture
def pump_settings(api_client: PumpApiClient, pump_id: str) -> SettingsResponse:
    response = api_client.get_settings(pump_id)
    assert response.status_code == HTTPStatus.OK, (
        f"Не удалось получить настройки помпы {pump_id}: "
        f"HTTP {response.status_code}, ответ: {response.text}"
    )
    return SettingsResponse.model_validate_json(response.content)


@pytest.fixture
def send_glucose(api_client: PumpApiClient) -> Callable[[str, float], None]:
    def send(pump_id: str, glucose_value: float) -> None:
        telemetry = TelemetryRequest(
            glucose_value=glucose_value,
            glucose_unit=GLUCOSE_UNIT,
            timestamp=datetime.now(UTC),
        )
        response = api_client.send_telemetry(pump_id, telemetry)
        assert response.status_code == HTTPStatus.OK, (
            f"Не удалось передать измерение {glucose_value} {GLUCOSE_UNIT} "
            f"для помпы {pump_id}: HTTP {response.status_code}, ответ: {response.text}"
        )

    return send


@pytest.fixture
def prepare_alerts(
    api_client: PumpApiClient, send_glucose: Callable[[str, float], None]
) -> Callable[[str, list[float]], list[Alert]]:
    def prepare(pump_id: str, glucose_values: list[float]) -> list[Alert]:
        for value in glucose_values:
            send_glucose(pump_id, value)

        response = api_client.get_alerts(pump_id)
        assert response.status_code == HTTPStatus.OK, (
            f"Не удалось получить подготовленные тревоги помпы {pump_id}: "
            f"HTTP {response.status_code}, ответ: {response.text}"
        )
        alerts = alerts_adapter.validate_json(response.content)
        assert len(alerts) == len(glucose_values), (
            f"Для помпы {pump_id} ожидалось {len(glucose_values)} тревог "
            f"после измерений {glucose_values}, получено: {len(alerts)}"
        )
        return alerts

    return prepare


@pytest.fixture
def blocked_pump(
    api_client: PumpApiClient, pump_id: str, send_glucose: Callable[[str, float], None]
) -> str:
    send_glucose(pump_id, LOW_CRITICAL_GLUCOSE)
    response = api_client.get_status(pump_id)
    assert response.status_code == HTTPStatus.OK, (
        f"Не удалось проверить блокировку помпы {pump_id}: "
        f"HTTP {response.status_code}, ответ: {response.text}"
    )
    state = PumpStateResponse.model_validate_json(response.content)
    assert state.bolus_status == BolusStatus.BLOCKED, (
        f"Ожидалась блокировка помпы {pump_id}, получен статус: {state.bolus_status}"
    )
    assert state.manual_action_required is True, (
        f"Для заблокированной помпы {pump_id} ожидалось manual_action_required=True, "
        f"получено: {state.manual_action_required}"
    )
    return pump_id
