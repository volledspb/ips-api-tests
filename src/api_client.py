from urllib.parse import quote

import allure
import requests

from src.config import PUMPS_URL, REQUEST_TIMEOUT_SECONDS
from src.models import Alert, ApiModel, TelemetryRequest
from src.reporting import attach_request, attach_response


class PumpApiClient:
    def __init__(self) -> None:
        self._session = requests.Session()

    def close(self) -> None:
        self._session.close()

    def _request(
        self, method: str, pump_id: str, path: str, payload: object = None
    ) -> requests.Response:
        url = f"{PUMPS_URL}/{quote(pump_id, safe='')}/{path}"
        if isinstance(payload, ApiModel):
            payload = payload.model_dump(mode="json")

        with allure.step(f"Отправить {method} /{path}"):
            attach_request(method, url, payload)
            response = self._session.request(
                method,
                url,
                json=payload,
                timeout=REQUEST_TIMEOUT_SECONDS,
                allow_redirects=False,
            )
            attach_response(response)
            return response

    def get_status(self, pump_id: str) -> requests.Response:
        return self._request("GET", pump_id, "status")

    def get_alerts(self, pump_id: str) -> requests.Response:
        return self._request("GET", pump_id, "alerts")

    def delete_alert(
        self, pump_id: str, alert: Alert | dict | list | None = None
    ) -> requests.Response:
        return self._request("DELETE", pump_id, "alerts", alert)

    def delete_all_alerts(self, pump_id: str) -> requests.Response:
        return self._request("DELETE", pump_id, "alerts/all")

    def post_alerts_all(self, pump_id: str) -> requests.Response:
        return self._request("POST", pump_id, "alerts/all")

    def reset_block(self, pump_id: str) -> requests.Response:
        return self._request("POST", pump_id, "block/reset")

    def send_telemetry(
        self, pump_id: str, telemetry: TelemetryRequest
    ) -> requests.Response:
        return self._request("POST", pump_id, "telemetry", telemetry)

    def get_settings(self, pump_id: str) -> requests.Response:
        return self._request("GET", pump_id, "settings")
