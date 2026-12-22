from collections import Counter
from http import HTTPStatus

import allure
from pydantic import ValidationError
from requests import Response

from src.api_client import PumpApiClient
from src.models import Alert, HTTPValidationError, MethodNotAllowedResponse, alerts_adapter


def read_alerts(response: Response) -> list[Alert]:
    operation = f"{response.request.method} {response.request.path_url}"
    assert response.status_code == HTTPStatus.OK, (
        f"{operation}: ожидался HTTP 200, получен {response.status_code}. Ответ: {response.text}"
    )
    try:
        return alerts_adapter.validate_json(response.content)
    except ValidationError as error:
        raise AssertionError(f"Ответ {operation} не соответствует схеме: {error}") from error


@allure.step("Получить список тревог и проверить ответ GET /alerts")
def get_pump_alerts(api_client: PumpApiClient, pump_id: str) -> list[Alert]:
    return read_alerts(api_client.get_alerts(pump_id))


def check_alerts(actual: list[Alert], expected: list[Alert], source: str) -> None:
    received = Counter(alert.model_dump_json() for alert in actual)
    wanted = Counter(alert.model_dump_json() for alert in expected)
    assert received == wanted, (
        f"{source}: не хватает тревог: {wanted - received}, лишние тревоги: {received - wanted}"
    )


@allure.step("Проверить ответ удаления и оставшиеся тревоги помпы")
def check_deleted_alerts(
    api_client: PumpApiClient, pump_id: str, response: Response, expected: list[Alert]
) -> None:
    check_alerts(read_alerts(response), expected, "Ответ DELETE")
    check_alerts(get_pump_alerts(api_client, pump_id), expected, "Список после удаления")


@allure.step("Проверить обработку запроса без совпадающей тревоги: {scenario}")
def check_unmatched_alert(
    api_client: PumpApiClient, pump_id: str, response: Response,
    expected: list[Alert], scenario: str,
) -> None:
    check_alerts(get_pump_alerts(api_client, pump_id), expected, scenario)
    if response.status_code == HTTPStatus.OK:
        check_alerts(read_alerts(response), expected, "Ответ DELETE")
    else:
        assert HTTPStatus.BAD_REQUEST <= response.status_code < HTTPStatus.INTERNAL_SERVER_ERROR, (
            f"DELETE /alerts — {scenario}: ожидалась корректная обработка без изменения "
            f"списка (HTTP 200 или 4xx), получен HTTP {response.status_code}. "
            f"Ответ: {response.text}"
        )


@allure.step("Проверить HTTP 422 и причину ошибки валидации")
def check_validation_error(response: Response, location: list[str], error_type: str) -> None:
    assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY, (
        f"Для {location} ожидался HTTP 422, получен {response.status_code}. Ответ: {response.text}"
    )
    try:
        error = HTTPValidationError.model_validate_json(response.content)
    except ValidationError as exc:
        raise AssertionError(f"Ответ HTTP 422 не соответствует схеме: {exc}") from exc

    assert isinstance(error.detail, list) and error.detail, "В ответе HTTP 422 нет описания ошибки"
    assert any(
        item.loc == location and item.type == error_type and item.msg.strip()
        for item in error.detail
    ), f"Ожидалась ошибка {error_type} в {location}, получено: {error.detail}"


@allure.step("Проверить HTTP 405, заголовок Allow и сообщение об ошибке")
def check_post_alerts_not_allowed(response: Response) -> None:
    assert response.status_code == HTTPStatus.METHOD_NOT_ALLOWED, (
        f"POST /alerts/all: ожидался HTTP 405, получен {response.status_code}. "
        f"Ответ: {response.text}"
    )
    allowed = response.headers.get("Allow")
    assert allowed == "DELETE", f"Ожидался заголовок Allow: DELETE, получено: {allowed!r}"

    try:
        error = MethodNotAllowedResponse.model_validate_json(response.content)
    except ValidationError as exc:
        raise AssertionError(f"Ответ HTTP 405 не соответствует схеме: {exc}") from exc

    assert error.detail == HTTPStatus.METHOD_NOT_ALLOWED.phrase, (
        f"Ожидалось сообщение 'Method Not Allowed', получено: {error.detail!r}"
    )
