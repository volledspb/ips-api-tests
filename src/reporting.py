import json

import allure
from requests import Response
from requests.exceptions import JSONDecodeError


def attach_request(method: str, url: str, payload: object) -> None:
    body = "Тело отсутствует" if payload is None else json.dumps(payload, ensure_ascii=False, indent=2)
    allure.attach(
        f"{method} {url}\n\n{body}",
        name="Запрос",
        attachment_type=allure.attachment_type.TEXT,
    )


def attach_response(response: Response) -> None:
    status = f"HTTP {response.status_code} {response.reason}"
    headers = [status]
    for name in ("Content-Type", "Allow"):
        if name in response.headers:
            headers.append(f"{name}: {response.headers[name]}")

    try:
        body = json.dumps(response.json(), ensure_ascii=False, indent=2)
    except JSONDecodeError:
        body = response.text or "Тело отсутствует"

    allure.attach(
        "\n".join(headers) + "\n\n" + body,
        name=f"Ответ: {status}",
        attachment_type=allure.attachment_type.TEXT,
    )
