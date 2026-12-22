from decimal import Decimal
from http import HTTPStatus

import allure
import pytest

from src.block_checks import check_active_block, check_reset_after_measurement, reset_block
from src.constants import (
    GLUCOSE_BOUNDARY_STEP,
    HIGH_CRITICAL_GLUCOSE,
    LOW_CRITICAL_GLUCOSE,
    LOW_WARNING_GLUCOSE,
    NORMAL_BASAL_SPEED_PC,
    NORMAL_GLUCOSE,
)
from src.models import BolusStatus
from src.status_checks import get_pump_status


@allure.feature("API помпы")
@allure.story("Сброс блокировки")
class TestResetBlock:
    @allure.title("Сброс без измерений отклоняется и не меняет состояние помпы")
    def test_reset_without_measurements(self, api_client, pump_id):
        before = get_pump_status(api_client, pump_id)
        assert before.current_glucose_value is None, "У новой помпы уже есть измерение глюкозы"

        reset_block(api_client, pump_id, HTTPStatus.FORBIDDEN)

        after = get_pump_status(api_client, pump_id)
        assert after == before, f"Отказ изменил состояние помпы: до {before}, после {after}"

    @allure.title("Сброс блокировки при глюкозе {glucose_value} ммоль/л")
    @pytest.mark.parametrize(
        ("glucose_value", "expected_status"),
        [
            pytest.param(1, HTTPStatus.FORBIDDEN, id="critical-low"),
            pytest.param(LOW_WARNING_GLUCOSE, HTTPStatus.FORBIDDEN, id="low"),
            pytest.param(NORMAL_GLUCOSE, HTTPStatus.OK, id="normal"),
            pytest.param(HIGH_CRITICAL_GLUCOSE, HTTPStatus.OK, id="critical-high"),
        ],
    )
    def test_reset_for_glucose(
        self, api_client, blocked_pump, send_glucose, glucose_value, expected_status
    ):
        send_glucose(blocked_pump, glucose_value)

        check_reset_after_measurement(api_client, blocked_pump, glucose_value, expected_status)

    @allure.title("Сброс блокировки на границе диапазона: {param_id}")
    @pytest.mark.parametrize(
        ("offset", "expected_status"),
        [
            pytest.param(-GLUCOSE_BOUNDARY_STEP, HTTPStatus.FORBIDDEN, id="below"),
            pytest.param(0, HTTPStatus.FORBIDDEN, id="at"),
            pytest.param(GLUCOSE_BOUNDARY_STEP, HTTPStatus.OK, id="above"),
        ],
    )
    def test_reset_threshold(
        self, api_client, blocked_pump, pump_settings, send_glucose, offset, expected_status
    ):
        threshold = pump_settings.low_notification_level
        value = float(Decimal(str(threshold)) + Decimal(str(offset)))
        allure.dynamic.title(f"Сброс при глюкозе {value} ммоль/л и пороге {threshold}")
        send_glucose(blocked_pump, value)

        check_reset_after_measurement(api_client, blocked_pump, value, expected_status)

    @allure.title("Сброс при нормальном измерении без активной блокировки")
    def test_reset_without_block(self, api_client, pump_id, send_glucose):
        send_glucose(pump_id, NORMAL_GLUCOSE)
        before = get_pump_status(api_client, pump_id)
        assert before.bolus_status == BolusStatus.ALLOWED, (
            f"До сброса ожидался статус allowed, получен {before.bolus_status}"
        )

        reset_block(api_client, pump_id, HTTPStatus.OK)

        after = get_pump_status(api_client, pump_id)
        assert after == before, f"Сброс изменил штатное состояние: до {before}, после {after}"

    @allure.title("Повторный сброс сохраняет состояние после первого сброса")
    def test_reset_twice(self, api_client, blocked_pump, send_glucose):
        send_glucose(blocked_pump, NORMAL_GLUCOSE)
        reset_block(api_client, blocked_pump, HTTPStatus.OK)
        first = get_pump_status(api_client, blocked_pump)
        assert first.manual_action_required is False, "Первый сброс не снял требование вмешательства"

        reset_block(api_client, blocked_pump, HTTPStatus.OK)

        second = get_pump_status(api_client, blocked_pump)
        assert second == first, f"Повторный сброс изменил состояние: до {first}, после {second}"

    @allure.title("После сброса и следующего нормального измерения подача восстанавливается")
    def test_recovery_after_next_measurement(self, api_client, blocked_pump, send_glucose):
        send_glucose(blocked_pump, NORMAL_GLUCOSE)
        reset_block(api_client, blocked_pump, HTTPStatus.OK)

        send_glucose(blocked_pump, NORMAL_GLUCOSE)
        state = get_pump_status(api_client, blocked_pump)

        assert state.manual_action_required is False, "Помпа повторно требует ручного сброса"
        assert state.bolus_status == BolusStatus.ALLOWED, (
            f"После следующего измерения ожидался статус allowed, получен {state.bolus_status}"
        )
        assert state.basal_speed_pc == NORMAL_BASAL_SPEED_PC, (
            f"После сброса ожидалась скорость {NORMAL_BASAL_SPEED_PC}%, "
            f"получено {state.basal_speed_pc}%"
        )

    @allure.title("Сброс первой помпы не снимает блокировку второй")
    def test_independent_pumps(self, api_client, blocked_pump, second_pump_id, send_glucose):
        send_glucose(second_pump_id, LOW_CRITICAL_GLUCOSE)
        send_glucose(second_pump_id, NORMAL_GLUCOSE)
        check_active_block(get_pump_status(api_client, second_pump_id))

        send_glucose(blocked_pump, NORMAL_GLUCOSE)
        check_reset_after_measurement(api_client, blocked_pump, NORMAL_GLUCOSE, HTTPStatus.OK)

        check_active_block(get_pump_status(api_client, second_pump_id))
