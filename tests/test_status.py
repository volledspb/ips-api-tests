from decimal import Decimal

import allure
import pytest

from src.constants import (
    BLOCKED_BASAL_SPEED_PC,
    GLUCOSE_BOUNDARY_STEP,
    HIGH_CRITICAL_GLUCOSE,
    HIGH_NOTIFICATION_BASAL_SPEED_PC,
    HIGH_NOTIFICATION_GLUCOSE,
    HIGH_WARNING_BASAL_SPEED_PC,
    HIGH_WARNING_GLUCOSE,
    LOW_CRITICAL_GLUCOSE,
    LOW_NOTIFICATION_BASAL_SPEED_PC,
    LOW_WARNING_BASAL_SPEED_PC,
    LOW_WARNING_GLUCOSE,
    NORMAL_BASAL_SPEED_PC,
    NORMAL_GLUCOSE,
)
from src.models import AlertLevel, BolusStatus, GlucoseLevel, PumpStateResponse
from src.status_checks import ExpectedState, check_measurement, get_pump_status


LOW_CRITICAL = ExpectedState(
    GlucoseLevel.LOW, AlertLevel.CRITICAL, BolusStatus.BLOCKED,
    BLOCKED_BASAL_SPEED_PC, manual_action_required=True,
)
LOW_WARNING = ExpectedState(
    GlucoseLevel.LOW, AlertLevel.WARNING, BolusStatus.SUSPENDED, LOW_WARNING_BASAL_SPEED_PC
)
LOW_NOTIFICATION = ExpectedState(
    GlucoseLevel.LOW, AlertLevel.NOTIFICATION, BolusStatus.WITH_WARNING,
    LOW_NOTIFICATION_BASAL_SPEED_PC,
)
NORMAL = ExpectedState(
    GlucoseLevel.NORMAL, AlertLevel.OFF, BolusStatus.ALLOWED, NORMAL_BASAL_SPEED_PC
)
HIGH_NOTIFICATION = ExpectedState(
    GlucoseLevel.HIGH, AlertLevel.NOTIFICATION, BolusStatus.ALLOWED,
    HIGH_NOTIFICATION_BASAL_SPEED_PC,
)
HIGH_WARNING = ExpectedState(
    GlucoseLevel.HIGH, AlertLevel.WARNING, BolusStatus.ALLOWED, HIGH_WARNING_BASAL_SPEED_PC
)
HIGH_CRITICAL = ExpectedState(
    GlucoseLevel.HIGH, AlertLevel.CRITICAL, BolusStatus.LIMIT_CHECK
)


def boundary_cases(threshold, below, at, above):
    return [
        pytest.param(threshold, -GLUCOSE_BOUNDARY_STEP, below, id=f"{threshold}-below"),
        pytest.param(threshold, 0, at, id=f"{threshold}-at"),
        pytest.param(threshold, GLUCOSE_BOUNDARY_STEP, above, id=f"{threshold}-above"),
    ]


@allure.feature("API помпы")
@allure.story("Получение состояния помпы")
class TestPumpStatus:
    @allure.title("Начальное состояние помпы без измерений")
    def test_initial_status(self, api_client, pump_id):
        expected = PumpStateResponse(
            is_on=True,
            current_glucose_value=None,
            glucose_level=GlucoseLevel.NORMAL,
            alert_level=AlertLevel.OFF,
            bolus_status=BolusStatus.ALLOWED,
            basal_speed_pc=NORMAL_BASAL_SPEED_PC,
            manual_action_required=False,
            message="",
            action_message="",
            alerts_count=0,
        )

        state = get_pump_status(api_client, pump_id)

        assert state.model_dump(mode="json") == expected.model_dump(mode="json"), (
            "Начальное состояние помпы не соответствует ожидаемому"
        )

    @allure.title("Состояние помпы на границе диапазона: {param_id}")
    @pytest.mark.parametrize(
        ("threshold", "offset", "expected"),
        [
            *boundary_cases("low_critical_level", LOW_CRITICAL, LOW_CRITICAL, LOW_WARNING),
            *boundary_cases("low_warning_level", LOW_WARNING, LOW_WARNING, LOW_NOTIFICATION),
            *boundary_cases("low_notification_level", LOW_NOTIFICATION, LOW_NOTIFICATION, NORMAL),
            *boundary_cases("high_notification_level", NORMAL, HIGH_NOTIFICATION, HIGH_NOTIFICATION),
            *boundary_cases("high_warning_level", HIGH_NOTIFICATION, HIGH_WARNING, HIGH_WARNING),
            *boundary_cases("high_critical_level", HIGH_WARNING, HIGH_CRITICAL, HIGH_CRITICAL),
        ],
    )
    def test_glucose_threshold(
        self, api_client, pump_id, pump_settings, send_glucose, threshold, offset, expected
    ):
        boundary = getattr(pump_settings, threshold)
        value = float(Decimal(str(boundary)) + Decimal(str(offset)))
        allure.dynamic.title(f"Глюкоза {value} ммоль/л при пороге {boundary}")

        send_glucose(pump_id, value)
        state = get_pump_status(api_client, pump_id)

        check_measurement(state, value, expected, pump_settings.user_max_basal_limit)

    @allure.title("Состояние помпы внутри диапазона: глюкоза {glucose_value} ммоль/л")
    @pytest.mark.parametrize(
        ("glucose_value", "expected"),
        [
            pytest.param(1, LOW_CRITICAL, id="low-critical-integer"),
            pytest.param(2.25, LOW_CRITICAL, id="low-critical-fraction"),
            pytest.param(3, LOW_WARNING, id="low-warning-integer"),
            pytest.param(3.555, LOW_WARNING, id="low-warning-fraction"),
            pytest.param(4, LOW_NOTIFICATION, id="low-notification-integer"),
            pytest.param(4.25, LOW_NOTIFICATION, id="low-notification-fraction"),
            pytest.param(NORMAL_GLUCOSE, NORMAL, id="normal-integer"),
            pytest.param(7.125, NORMAL, id="normal-fraction"),
            pytest.param(12, HIGH_NOTIFICATION, id="high-notification-integer"),
            pytest.param(12.35, HIGH_NOTIFICATION, id="high-notification-fraction"),
            pytest.param(15, HIGH_WARNING, id="high-warning-integer"),
            pytest.param(15.125, HIGH_WARNING, id="high-warning-fraction"),
            pytest.param(HIGH_CRITICAL_GLUCOSE, HIGH_CRITICAL, id="high-critical-integer"),
            pytest.param(25.5, HIGH_CRITICAL, id="high-critical-fraction"),
        ],
    )
    def test_glucose_inside_range(
        self, api_client, pump_id, pump_settings, send_glucose, glucose_value, expected
    ):
        send_glucose(pump_id, glucose_value)
        state = get_pump_status(api_client, pump_id)

        check_measurement(state, glucose_value, expected, pump_settings.user_max_basal_limit)

    @allure.title("Возврат к нормальному состоянию после предупреждения о низкой глюкозе")
    def test_return_to_normal(self, api_client, pump_id, pump_settings, send_glucose):
        send_glucose(pump_id, LOW_WARNING_GLUCOSE)
        before = get_pump_status(api_client, pump_id)
        assert before.alert_level == AlertLevel.WARNING, (
            f"До нормализации ожидалось предупреждение, получено {before.alert_level}"
        )

        send_glucose(pump_id, NORMAL_GLUCOSE)
        after = get_pump_status(api_client, pump_id)

        check_measurement(after, NORMAL_GLUCOSE, NORMAL, pump_settings.user_max_basal_limit)

    @allure.title("Измерение на второй помпе не меняет состояние первой")
    def test_independent_pumps(self, api_client, pump_id, second_pump_id, send_glucose):
        send_glucose(pump_id, NORMAL_GLUCOSE)
        before = get_pump_status(api_client, pump_id)

        send_glucose(second_pump_id, LOW_CRITICAL_GLUCOSE)
        second = get_pump_status(api_client, second_pump_id)
        after = get_pump_status(api_client, pump_id)

        assert second.alert_level == AlertLevel.CRITICAL, (
            f"На второй помпе ожидалась критическая тревога, получено {second.alert_level}"
        )
        assert after == before, (
            f"Измерение на второй помпе изменило состояние первой: до {before}, после {after}"
        )

    @allure.title("Счётчик учитывает все тревоги, включая повторные")
    def test_alerts_count(self, api_client, pump_id, send_glucose_values):
        values = [HIGH_NOTIFICATION_GLUCOSE, HIGH_WARNING_GLUCOSE, HIGH_WARNING_GLUCOSE]
        send_glucose_values(pump_id, values)

        state = get_pump_status(api_client, pump_id)

        assert state.alerts_count == len(values), (
            f"После измерений {values} ожидалось {len(values)} тревог, "
            f"получено {state.alerts_count}"
        )
