import allure
import pytest

from src.alert_checks import (
    check_alerts,
    check_deleted_alerts,
    check_post_alerts_not_allowed,
    check_unmatched_alert,
    check_validation_error,
    get_pump_alerts,
)
from src.constants import (
    HIGH_CRITICAL_GLUCOSE,
    HIGH_NOTIFICATION_GLUCOSE,
    HIGH_WARNING_GLUCOSE,
    LOW_WARNING_GLUCOSE,
)
from src.models import Alert
from src.status_checks import get_pump_status


@allure.feature("API помпы")
@allure.story("Удаление отдельной тревоги")
class TestDeleteAlert:
    @allure.title("Удаление единственной тревоги оставляет пустой список")
    def test_delete_only_alert(self, api_client, pump_id, prepare_alerts):
        alerts = prepare_alerts(pump_id, [HIGH_NOTIFICATION_GLUCOSE])

        response = api_client.delete_alert(pump_id, alerts[0])

        check_deleted_alerts(api_client, pump_id, response, [])

    @allure.title("Удаление {position} тревоги сохраняет остальные записи")
    @pytest.mark.parametrize(
        ("position", "index"),
        [
            pytest.param("первой", 0, id="first"),
            pytest.param("средней", 1, id="middle"),
            pytest.param("последней", -1, id="last"),
        ],
    )
    def test_delete_by_position(self, api_client, pump_id, prepare_alerts, position, index):
        values = [HIGH_NOTIFICATION_GLUCOSE, LOW_WARNING_GLUCOSE, HIGH_CRITICAL_GLUCOSE]
        remaining = prepare_alerts(pump_id, values)
        target = remaining.pop(index)

        response = api_client.delete_alert(pump_id, target)

        check_deleted_alerts(api_client, pump_id, response, remaining)

    @allure.title("Из двух одинаковых тревог удаляется только запись с выбранным временем")
    def test_delete_one_of_similar_alerts(self, api_client, pump_id, prepare_alerts):
        first, second = prepare_alerts(pump_id, [HIGH_WARNING_GLUCOSE, HIGH_WARNING_GLUCOSE])
        assert first.timestamp != second.timestamp, "Тревоги должны отличаться временем создания"

        response = api_client.delete_alert(pump_id, second)

        check_deleted_alerts(api_client, pump_id, response, [first])

    @allure.title("Удаление одной тревоги уменьшает счётчик на единицу")
    def test_alerts_count_after_deletion(self, api_client, pump_id, prepare_alerts):
        alerts = prepare_alerts(pump_id, [HIGH_NOTIFICATION_GLUCOSE, HIGH_WARNING_GLUCOSE])
        before = get_pump_status(api_client, pump_id)
        assert before.alerts_count == len(alerts), (
            f"До удаления ожидалось {len(alerts)} тревог, получено {before.alerts_count}"
        )

        response = api_client.delete_alert(pump_id, alerts[0])

        check_deleted_alerts(api_client, pump_id, response, alerts[1:])
        after = get_pump_status(api_client, pump_id)
        assert after.alerts_count == before.alerts_count - 1, (
            f"После удаления ожидалось {before.alerts_count - 1} тревог, "
            f"получено {after.alerts_count}"
        )

    @allure.title("Удаление тревоги на одной помпе не затрагивает другую")
    def test_independent_pumps(self, api_client, pump_id, second_pump_id, prepare_alerts):
        first = prepare_alerts(pump_id, [HIGH_WARNING_GLUCOSE])
        second = prepare_alerts(second_pump_id, [HIGH_WARNING_GLUCOSE])

        response = api_client.delete_alert(pump_id, first[0])

        check_deleted_alerts(api_client, pump_id, response, [])
        check_alerts(get_pump_alerts(api_client, second_pump_id), second, "Вторая помпа")

    @allure.title("Удаление отсутствующей тревоги не меняет список и не вызывает ошибку сервера")
    def test_delete_nonexistent_alert(self, api_client, pump_id, second_pump_id, prepare_alerts):
        alerts = prepare_alerts(pump_id, [HIGH_NOTIFICATION_GLUCOSE])
        other = prepare_alerts(second_pump_id, [LOW_WARNING_GLUCOSE])

        response = api_client.delete_alert(pump_id, other[0])

        check_unmatched_alert(api_client, pump_id, response, alerts, "тревога другой помпы")

    @allure.title("Повторное удаление тревоги не затрагивает оставшуюся запись")
    def test_delete_alert_twice(self, api_client, pump_id, prepare_alerts):
        target, remaining = prepare_alerts(pump_id, [HIGH_WARNING_GLUCOSE, HIGH_CRITICAL_GLUCOSE])
        first = api_client.delete_alert(pump_id, target)
        check_deleted_alerts(api_client, pump_id, first, [remaining])

        repeated = api_client.delete_alert(pump_id, target)

        check_unmatched_alert(api_client, pump_id, repeated, [remaining], "повторное удаление")

    @allure.title("Удаление тревоги: {scenario}")
    @pytest.mark.parametrize(
        ("scenario", "excluded_fields"),
        [
            pytest.param("пустой объект", set(Alert.model_fields), id="empty-object"),
            pytest.param("отсутствует уровень тревоги", {"level"}, id="missing-level"),
            pytest.param("отсутствует время тревоги", {"timestamp"}, id="missing-timestamp"),
        ],
    )
    def test_incomplete_alert(
        self, api_client, pump_id, prepare_alerts, scenario, excluded_fields
    ):
        alerts = prepare_alerts(pump_id, [HIGH_WARNING_GLUCOSE])
        payload = alerts[0].model_dump(mode="json", exclude=excluded_fields)

        response = api_client.delete_alert(pump_id, payload)

        check_unmatched_alert(api_client, pump_id, response, alerts, scenario)

    @allure.title("Отклонение запроса на удаление: {scenario}")
    @pytest.mark.parametrize(
        ("scenario", "payload", "error_type"),
        [
            pytest.param("отсутствует тело запроса", None, "missing", id="no-body"),
            pytest.param("массив вместо объекта", [], "model_attributes_type", id="array"),
        ],
    )
    def test_invalid_body(self, api_client, pump_id, prepare_alerts, scenario, payload, error_type):
        alerts = prepare_alerts(pump_id, [HIGH_NOTIFICATION_GLUCOSE])

        response = api_client.delete_alert(pump_id, payload)

        check_validation_error(response, ["body"], error_type)
        check_alerts(get_pump_alerts(api_client, pump_id), alerts, scenario)

    @allure.title("Отклонение запроса на удаление: {scenario}")
    @pytest.mark.parametrize(
        ("scenario", "field", "value", "error_type"),
        [
            pytest.param("неизвестный уровень", "level", "unknown", "enum", id="unknown-level"),
            pytest.param(
                "некорректная дата", "timestamp", "bad-date", "datetime_from_date_parsing",
                id="invalid-timestamp",
            ),
            pytest.param("null вместо даты", "timestamp", None, "datetime_type", id="null-date"),
            pytest.param("число вместо сообщения", "message", 123, "string_type", id="number"),
        ],
    )
    def test_invalid_field(
        self, api_client, pump_id, prepare_alerts, scenario, field, value, error_type
    ):
        alerts = prepare_alerts(pump_id, [HIGH_NOTIFICATION_GLUCOSE])
        payload = alerts[0].model_dump(mode="json")
        payload[field] = value

        response = api_client.delete_alert(pump_id, payload)

        check_validation_error(response, ["body", field], error_type)
        check_alerts(get_pump_alerts(api_client, pump_id), alerts, scenario)


@allure.feature("API помпы")
@allure.story("Удаление всех тревог")
class TestDeleteAllAlerts:
    @allure.title("Очистка списка тревог: {scenario}")
    @pytest.mark.parametrize(
        ("scenario", "values"),
        [
            pytest.param("пустой список", [], id="empty"),
            pytest.param("одна тревога", [LOW_WARNING_GLUCOSE], id="single"),
            pytest.param(
                "тревоги разных уровней",
                [HIGH_NOTIFICATION_GLUCOSE, LOW_WARNING_GLUCOSE, HIGH_CRITICAL_GLUCOSE],
                id="different-levels",
            ),
            pytest.param(
                "повторяющиеся тревоги",
                [HIGH_CRITICAL_GLUCOSE, HIGH_WARNING_GLUCOSE, HIGH_WARNING_GLUCOSE],
                id="duplicates",
            ),
        ],
    )
    def test_clear_alerts(self, api_client, pump_id, prepare_alerts, scenario, values):
        prepare_alerts(pump_id, values)

        response = api_client.delete_all_alerts(pump_id)

        check_deleted_alerts(api_client, pump_id, response, [])

    @allure.title("Повторная очистка проходит успешно и оставляет список пустым")
    def test_clear_alerts_twice(self, api_client, pump_id, prepare_alerts):
        prepare_alerts(pump_id, [HIGH_NOTIFICATION_GLUCOSE, HIGH_WARNING_GLUCOSE])
        first = api_client.delete_all_alerts(pump_id)
        check_deleted_alerts(api_client, pump_id, first, [])

        repeated = api_client.delete_all_alerts(pump_id)

        check_deleted_alerts(api_client, pump_id, repeated, [])

    @allure.title("После удаления всех тревог счётчик в статусе помпы равен нулю")
    def test_clear_alerts_resets_count(self, api_client, pump_id, prepare_alerts):
        values = [HIGH_NOTIFICATION_GLUCOSE, HIGH_WARNING_GLUCOSE, HIGH_CRITICAL_GLUCOSE]
        alerts = prepare_alerts(pump_id, values)
        before = get_pump_status(api_client, pump_id)
        assert before.alerts_count == len(alerts), (
            f"До очистки ожидалось {len(alerts)} тревог, получено {before.alerts_count}"
        )

        response = api_client.delete_all_alerts(pump_id)

        check_deleted_alerts(api_client, pump_id, response, [])
        after = get_pump_status(api_client, pump_id)
        assert after.alerts_count == 0, (
            f"После очистки ожидался нулевой счётчик тревог, получено {after.alerts_count}"
        )

    @allure.title("Очистка тревог первой помпы сохраняет все записи второй")
    def test_clear_alerts_isolated(self, api_client, pump_id, second_pump_id, prepare_alerts):
        prepare_alerts(pump_id, [HIGH_WARNING_GLUCOSE, HIGH_NOTIFICATION_GLUCOSE])
        second = prepare_alerts(second_pump_id, [HIGH_WARNING_GLUCOSE, LOW_WARNING_GLUCOSE])

        response = api_client.delete_all_alerts(pump_id)

        check_deleted_alerts(api_client, pump_id, response, [])
        check_alerts(get_pump_alerts(api_client, second_pump_id), second, "Вторая помпа")


@allure.feature("API помпы")
@allure.story("Метод POST /alerts/all")
@allure.title("POST /alerts/all возвращает 405 и сохраняет список: {scenario}")
@pytest.mark.parametrize(
    ("scenario", "values"),
    [
        pytest.param("нет тревог", [], id="empty"),
        pytest.param(
            "есть тревоги разных уровней",
            [HIGH_NOTIFICATION_GLUCOSE, LOW_WARNING_GLUCOSE, HIGH_CRITICAL_GLUCOSE],
            id="with-alerts",
        ),
    ],
)
def test_post_alerts_all_not_allowed(api_client, pump_id, prepare_alerts, scenario, values):
    alerts = prepare_alerts(pump_id, values)
    before = get_pump_status(api_client, pump_id)
    assert before.alerts_count == len(alerts), (
        f"До POST /alerts/all ожидалось {len(alerts)} тревог, получено {before.alerts_count}"
    )

    response = api_client.post_alerts_all(pump_id)

    check_post_alerts_not_allowed(response)
    check_alerts(get_pump_alerts(api_client, pump_id), alerts, "После POST /alerts/all")
    after = get_pump_status(api_client, pump_id)
    assert after.alerts_count == before.alerts_count, (
        f"POST /alerts/all изменил счётчик тревог: "
        f"до запроса {before.alerts_count}, после {after.alerts_count}"
    )
