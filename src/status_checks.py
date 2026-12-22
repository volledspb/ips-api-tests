from http import HTTPStatus
from typing import NamedTuple

import allure
from pydantic import ValidationError

from src.api_client import PumpApiClient
from src.models import AlertLevel, BolusStatus, GlucoseLevel, PumpStateResponse


class ExpectedState(NamedTuple):
    glucose_level: GlucoseLevel
    alert_level: AlertLevel
    bolus_status: BolusStatus
    basal_speed_pc: int | None = None
    manual_action_required: bool = False


@allure.step("Получить состояние помпы и проверить ответ GET /status")
def get_pump_status(api_client: PumpApiClient, pump_id: str) -> PumpStateResponse:
    response = api_client.get_status(pump_id)
    assert response.status_code == HTTPStatus.OK, (
        f"GET /status для помпы {pump_id}: ожидался HTTP 200, "
        f"получен {response.status_code}. Ответ: {response.text}"
    )
    try:
        return PumpStateResponse.model_validate_json(response.content)
    except ValidationError as error:
        raise AssertionError(f"Ответ GET /status не соответствует схеме: {error}") from error


@allure.step("Проверить состояние помпы после измерения {glucose_value}")
def check_measurement(
    state: PumpStateResponse,
    glucose_value: float,
    expected: ExpectedState,
    max_basal_speed_pc: int,
) -> None:
    speed = expected.basal_speed_pc
    if speed is None:
        speed = max_basal_speed_pc

    assert state.current_glucose_value == glucose_value, (
        f"Ожидалось измерение {glucose_value}, получено {state.current_glucose_value}"
    )
    assert state.glucose_level == expected.glucose_level, (
        f"При глюкозе {glucose_value} ожидалась категория {expected.glucose_level}, "
        f"получена {state.glucose_level}"
    )
    assert state.alert_level == expected.alert_level, (
        f"При глюкозе {glucose_value} ожидался уровень тревоги {expected.alert_level}, "
        f"получен {state.alert_level}"
    )
    assert state.bolus_status == expected.bolus_status, (
        f"При глюкозе {glucose_value} ожидался статус болюса {expected.bolus_status}, "
        f"получен {state.bolus_status}"
    )
    assert state.basal_speed_pc == speed, (
        f"При глюкозе {glucose_value} ожидалась скорость подачи {speed}%, "
        f"получено {state.basal_speed_pc}%"
    )
    assert state.manual_action_required is expected.manual_action_required, (
        f"При глюкозе {glucose_value} ожидалось ручное вмешательство: "
        f"{expected.manual_action_required}, получено: {state.manual_action_required}"
    )
