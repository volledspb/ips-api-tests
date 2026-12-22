from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from http import HTTPStatus
from uuid import uuid4

import allure
import pytest

from src.alert_checks import get_pump_alerts
from src.api_client import PumpApiClient
from src.block_checks import check_active_block
from src.constants import GLUCOSE_UNIT, LOW_CRITICAL_GLUCOSE
from src.models import Alert, SettingsResponse, TelemetryRequest
from src.status_checks import get_pump_status


@pytest.fixture
@allure.title("Создать API-клиент")
def api_client() -> Iterator[PumpApiClient]:
    client = PumpApiClient()
    try:
        yield client
    finally:
        client.close()


def _new_pump_id() -> str:
    return f"test-{uuid4().hex}"


@pytest.fixture
@allure.title("Выделить уникальный идентификатор помпы")
def pump_id() -> str:
    return _new_pump_id()


@pytest.fixture
@allure.title("Выделить идентификатор второй помпы")
def second_pump_id() -> str:
    return _new_pump_id()


@pytest.fixture
@allure.title("Получить настройки помпы")
def pump_settings(api_client: PumpApiClient, pump_id: str) -> SettingsResponse:
    response = api_client.get_settings(pump_id)
    assert response.status_code == HTTPStatus.OK, (
        f"Не удалось получить настройки помпы {pump_id}: "
        f"HTTP {response.status_code}, ответ: {response.text}"
    )
    return SettingsResponse.model_validate_json(response.content)


@pytest.fixture
@allure.title("Подготовить отправку измерений")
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
@allure.title("Подготовить отправку последовательности измерений")
def send_glucose_values(
    send_glucose: Callable[[str, float], None]
) -> Callable[[str, list[float]], None]:
    @allure.step("Отправить измерения {glucose_values}")
    def send(pump_id: str, glucose_values: list[float]) -> None:
        for value in glucose_values:
            send_glucose(pump_id, value)

    return send


@pytest.fixture
@allure.title("Подготовить создание тревог")
def prepare_alerts(
    api_client: PumpApiClient, send_glucose_values: Callable[[str, list[float]], None]
) -> Callable[[str, list[float]], list[Alert]]:
    @allure.step("Подготовить тревоги по измерениям {glucose_values}")
    def prepare(pump_id: str, glucose_values: list[float]) -> list[Alert]:
        send_glucose_values(pump_id, glucose_values)

        alerts = get_pump_alerts(api_client, pump_id)
        assert len(alerts) == len(glucose_values), (
            f"Для помпы {pump_id} ожидалось {len(glucose_values)} тревог "
            f"после измерений {glucose_values}, получено: {len(alerts)}"
        )
        return alerts

    return prepare


@pytest.fixture
@allure.title("Заблокировать помпу критически низким измерением")
def blocked_pump(
    api_client: PumpApiClient, pump_id: str, send_glucose: Callable[[str, float], None]
) -> str:
    send_glucose(pump_id, LOW_CRITICAL_GLUCOSE)
    check_active_block(get_pump_status(api_client, pump_id))
    return pump_id
