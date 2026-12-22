from http import HTTPStatus

import allure
from pydantic import ValidationError

from src.api_client import PumpApiClient
from src.models import Alert, alerts_adapter


@allure.step("Получить список тревог и проверить ответ GET /alerts")
def get_pump_alerts(api_client: PumpApiClient, pump_id: str) -> list[Alert]:
    response = api_client.get_alerts(pump_id)
    assert response.status_code == HTTPStatus.OK, (
        f"GET /alerts для помпы {pump_id}: ожидался HTTP 200, "
        f"получен {response.status_code}. Ответ: {response.text}"
    )
    try:
        return alerts_adapter.validate_json(response.content)
    except ValidationError as error:
        raise AssertionError(f"Ответ GET /alerts не соответствует схеме: {error}") from error
