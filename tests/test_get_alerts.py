from collections import Counter
from datetime import datetime
from typing import NamedTuple

import allure
import pytest

from src.alert_checks import get_pump_alerts
from src.constants import (
    HIGH_CRITICAL_GLUCOSE,
    HIGH_NOTIFICATION_GLUCOSE,
    HIGH_WARNING_GLUCOSE,
    LOW_CRITICAL_GLUCOSE,
    LOW_NOTIFICATION_GLUCOSE,
    LOW_WARNING_GLUCOSE,
)
from src.models import AlertLevel
from src.status_checks import get_pump_status


class AlertCase(NamedTuple):
    glucose_value: float
    level: AlertLevel
    message: str


LOW_NOTIFICATION = AlertCase(
    LOW_NOTIFICATION_GLUCOSE, AlertLevel.NOTIFICATION, "Понижение уровня глюкозы"
)
LOW_WARNING = AlertCase(
    LOW_WARNING_GLUCOSE, AlertLevel.WARNING, "Существенное понижение уровня глюкозы"
)
LOW_CRITICAL = AlertCase(
    LOW_CRITICAL_GLUCOSE, AlertLevel.CRITICAL, "Критическое понижение уровня глюкозы!"
)
HIGH_NOTIFICATION = AlertCase(
    HIGH_NOTIFICATION_GLUCOSE, AlertLevel.NOTIFICATION, "Повышение уровня глюкозы"
)
HIGH_WARNING = AlertCase(
    HIGH_WARNING_GLUCOSE, AlertLevel.WARNING, "Существенное повышение уровня глюкозы"
)
HIGH_CRITICAL = AlertCase(
    HIGH_CRITICAL_GLUCOSE, AlertLevel.CRITICAL, "Критическое повышение уровня глюкозы!"
)


@allure.feature("API помпы")
@allure.story("Получение тревог")
class TestGetAlerts:
    @allure.title("У новой помпы список тревог пуст")
    def test_empty_alerts(self, api_client, pump_id):
        alerts = get_pump_alerts(api_client, pump_id)

        assert alerts == [], f"У новой помпы ожидался пустой список тревог, получено: {alerts}"

    @allure.title("Одна тревога при глюкозе {glucose_value} ммоль/л: {expected_message}")
    @pytest.mark.parametrize(
        ("glucose_value", "expected_level", "expected_message"),
        [
            pytest.param(*LOW_NOTIFICATION, id="low-notification"),
            pytest.param(*LOW_WARNING, id="low-warning"),
            pytest.param(*LOW_CRITICAL, id="low-critical"),
            pytest.param(*HIGH_NOTIFICATION, id="high-notification"),
            pytest.param(*HIGH_WARNING, id="high-warning"),
            pytest.param(*HIGH_CRITICAL, id="high-critical"),
        ],
    )
    def test_single_alert(
        self, api_client, pump_id, send_glucose, glucose_value, expected_level, expected_message
    ):
        send_glucose(pump_id, glucose_value)
        alerts = get_pump_alerts(api_client, pump_id)

        assert len(alerts) == 1, f"Ожидалась одна тревога, получено: {len(alerts)}"
        alert = alerts[0]
        assert alert.level == expected_level, (
            f"При глюкозе {glucose_value} ожидался уровень {expected_level}, получен {alert.level}"
        )
        assert alert.message == expected_message, (
            f"Ожидалось сообщение {expected_message!r}, получено {alert.message!r}"
        )
        assert isinstance(alert.level_str, str) and alert.level_str.strip(), (
            f"Нет названия уровня тревоги: {alert.level_str!r}"
        )
        assert isinstance(alert.action_message, str) and alert.action_message.strip(), (
            f"Нет описания действия помпы: {alert.action_message!r}"
        )
        assert isinstance(alert.timestamp, datetime), (
            f"Ожидалась временная метка тревоги, получено: {alert.timestamp!r}"
        )

    @allure.title("Состав тревог при передаче измерений {order}")
    @pytest.mark.parametrize(
        ("order", "cases"),
        [
            pytest.param(
                "по возрастанию",
                [LOW_WARNING, LOW_NOTIFICATION, HIGH_WARNING, HIGH_CRITICAL],
                id="ascending",
            ),
            pytest.param(
                "по убыванию",
                [HIGH_CRITICAL, HIGH_WARNING, LOW_NOTIFICATION, LOW_WARNING],
                id="descending",
            ),
            pytest.param(
                "в произвольном порядке",
                [HIGH_WARNING, LOW_WARNING, HIGH_CRITICAL, LOW_NOTIFICATION],
                id="mixed",
            ),
        ],
    )
    def test_alerts_for_different_orders(self, api_client, pump_id, send_glucose, order, cases):
        for case in cases:
            send_glucose(pump_id, case.glucose_value)

        alerts = get_pump_alerts(api_client, pump_id)

        expected = Counter((case.level, case.message) for case in cases)
        actual = Counter((alert.level, alert.message) for alert in alerts)
        assert actual == expected, (
            f"При передаче измерений {order} не хватает тревог: {expected - actual}, "
            f"лишние тревоги: {actual - expected}"
        )

    @allure.title("Два одинаковых измерения создают две отдельные записи о тревоге")
    def test_repeated_alerts(self, api_client, pump_id, send_glucose):
        values = [HIGH_CRITICAL_GLUCOSE, HIGH_CRITICAL_GLUCOSE]
        for value in values:
            send_glucose(pump_id, value)

        alerts = get_pump_alerts(api_client, pump_id)

        assert len(alerts) == len(values), (
            f"После {len(values)} одинаковых измерений получено тревог: {len(alerts)}"
        )
        for alert in alerts:
            assert alert.level == HIGH_CRITICAL.level and alert.message == HIGH_CRITICAL.message, (
                f"Ожидалась тревога о критическом повышении глюкозы, получено: {alert}"
            )
            assert isinstance(alert.timestamp, datetime), f"Нет времени тревоги: {alert}"
        assert alerts[0].timestamp != alerts[1].timestamp, (
            f"У двух тревог совпали временные метки: {alerts[0].timestamp}"
        )

    @allure.title("Количество полученных тревог совпадает со счётчиком в статусе помпы")
    def test_alerts_count_matches_status(self, api_client, pump_id, send_glucose):
        values = [HIGH_NOTIFICATION_GLUCOSE, LOW_WARNING_GLUCOSE, HIGH_CRITICAL_GLUCOSE]
        for value in values:
            send_glucose(pump_id, value)

        alerts = get_pump_alerts(api_client, pump_id)
        state = get_pump_status(api_client, pump_id)

        assert len(alerts) == len(values), (
            f"После измерений {values} ожидалось {len(values)} тревог, получено {len(alerts)}"
        )
        assert state.alerts_count == len(alerts), (
            f"GET /alerts вернул {len(alerts)} тревог, а в статусе указано {state.alerts_count}"
        )

    @allure.title("Каждая помпа возвращает только свои тревоги")
    def test_independent_alerts(self, api_client, pump_id, second_pump_id, send_glucose):
        send_glucose(pump_id, LOW_WARNING_GLUCOSE)
        send_glucose(second_pump_id, HIGH_WARNING_GLUCOSE)

        first = get_pump_alerts(api_client, pump_id)
        second = get_pump_alerts(api_client, second_pump_id)

        assert [alert.message for alert in first] == [LOW_WARNING.message], (
            f"У первой помпы ожидалась только тревога о понижении глюкозы, получено: {first}"
        )
        assert [alert.message for alert in second] == [HIGH_WARNING.message], (
            f"У второй помпы ожидалась только тревога о повышении глюкозы, получено: {second}"
        )
