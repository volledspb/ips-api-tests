from datetime import datetime
from enum import StrEnum

from pydantic import MISSING, BaseModel, ConfigDict, TypeAdapter


class GlucoseLevel(StrEnum):
    LOW = "low"
    NORMAL = "normal"
    HIGH = "high"


class AlertLevel(StrEnum):
    OFF = "off"
    NOTIFICATION = "notification"
    WARNING = "warning"
    CRITICAL = "critical"


class BolusStatus(StrEnum):
    PUMP_OFF = "pump_off"
    LIMIT_CHECK = "limit_check"
    ALLOWED = "allowed"
    WITH_WARNING = "with_warning"
    SUSPENDED = "suspended"
    BLOCKED = "blocked"


class ApiModel(BaseModel):
    model_config = ConfigDict(strict=True)


class PumpStateResponse(ApiModel):
    # MISSING = поля нет в JSON, None = сервер передал null.
    is_on: bool | None | MISSING = MISSING
    current_glucose_value: float | None | MISSING = MISSING
    glucose_level: GlucoseLevel | None | MISSING = MISSING
    alert_level: AlertLevel | None | MISSING = MISSING
    bolus_status: BolusStatus | None | MISSING = MISSING
    basal_speed_pc: int | None | MISSING = MISSING
    manual_action_required: bool | None | MISSING = MISSING
    message: str | None | MISSING = MISSING
    action_message: str | None | MISSING = MISSING
    alerts_count: int | MISSING = MISSING


class Alert(ApiModel):

    level: AlertLevel | MISSING = MISSING
    level_str: str | MISSING = MISSING
    message: str | MISSING = MISSING
    action_message: str | MISSING = MISSING
    timestamp: datetime | MISSING = MISSING


alerts_adapter = TypeAdapter(list[Alert])


class ResetBlockResponse(ApiModel):
    status: str
    message: str


class MethodNotAllowedResponse(ApiModel):
    detail: str


class ValidationErrorDetail(ApiModel):
    loc: list[str | int]
    msg: str
    type: str
    input: object = MISSING
    ctx: dict[str, object] | MISSING = MISSING


class HTTPValidationError(ApiModel):
    detail: list[ValidationErrorDetail] | MISSING = MISSING


class TelemetryRequest(ApiModel):
    glucose_value: float
    glucose_unit: str
    timestamp: datetime


class SettingsRange(ApiModel):
    min_level: float | MISSING = MISSING
    max_level: float | MISSING = MISSING
    min_basal: int | MISSING = MISSING
    max_basal: int | MISSING = MISSING


class SettingsResponse(ApiModel):
    low_critical_level: float
    low_warning_level: float
    low_notification_level: float
    high_notification_level: float
    high_warning_level: float
    high_critical_level: float
    user_max_basal_limit: int
    range: SettingsRange | MISSING = MISSING
