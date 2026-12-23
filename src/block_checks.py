from http import HTTPStatus

import allure
from pydantic import ValidationError

from src.api_client import PumpApiClient
from src.constants import BLOCKED_BASAL_SPEED_PC
from src.models import BolusStatus, PumpStateResponse, ResetBlockResponse
from src.status_checks import get_pump_status


RESET_RESPONSES = {
    HTTPStatus.OK: ResetBlockResponse(status="OK", message="Блокировка помпы снята"),
    HTTPStatus.FORBIDDEN: ResetBlockResponse(
        status="FAILED",
        message="Блокировка помпы не может быть снята при текущем уровне глюкозы",
    ),
}


@allure.step("Проверить, что помпа заблокирована и требует ручного сброса")
def check_active_block(state: PumpStateResponse) -> None:
    assert state.bolus_status == BolusStatus.BLOCKED, (
        f"Ожидался статус blocked, получен {state.bolus_status}"
    )
    assert state.manual_action_required is True, (
        f"Ожидалось manual_action_required=True, получено {state.manual_action_required}"
    )
    assert state.basal_speed_pc == BLOCKED_BASAL_SPEED_PC, (
        f"При блокировке ожидалась скорость {BLOCKED_BASAL_SPEED_PC}%, "
        f"получено {state.basal_speed_pc}%"
    )


@allure.step("Отправить POST /block/reset и проверить ответ сервера")
def reset_block(
    api_client: PumpApiClient, pump_id: str, expected_status: HTTPStatus
) -> None:
    response = api_client.reset_block(pump_id)
    assert response.status_code == expected_status, (
        f"POST /block/reset: ожидался HTTP {expected_status.value}, "
        f"получен {response.status_code}. Ответ: {response.text}"
    )
    try:
        result = ResetBlockResponse.model_validate_json(response.content)
    except ValidationError as error:
        raise AssertionError(f"Ответ POST /block/reset не соответствует схеме: {error}") from error

    expected = RESET_RESPONSES[expected_status]
    assert result.status == expected.status, (
        f"Ожидался результат сброса {expected.status}, получен {result.status}"
    )
    assert result.message == expected.message, (
        f"Ожидалось сообщение {expected.message!r}, получено {result.message!r}"
    )


@allure.step("Проверить сброс блокировки при глюкозе {glucose_value} ммоль/л")
def check_reset_after_measurement(
    api_client: PumpApiClient, pump_id: str, glucose_value: float, expected_status: HTTPStatus
) -> None:
    before = get_pump_status(api_client, pump_id)
    assert before.current_glucose_value == glucose_value, (
        f"Перед сбросом ожидалось измерение {glucose_value}, получено {before.current_glucose_value}"
    )
    check_active_block(before)

    reset_block(api_client, pump_id, expected_status)

    after = get_pump_status(api_client, pump_id)
    if expected_status == HTTPStatus.FORBIDDEN:
        check_active_block(after)
    else:
        assert after.manual_action_required is False, (
            f"После успешного сброса ожидалось manual_action_required=False, "
            f"получено {after.manual_action_required}"
        )
