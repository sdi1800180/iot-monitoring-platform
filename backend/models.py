"""Validated messages shared by ingestion and the HTTP API."""

from datetime import datetime, timezone
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field


class RiskLevel(str, Enum):
    LOW = "LOW_RISK"
    MEDIUM = "MEDIUM_RISK"
    HIGH = "HIGH_RISK"


class Position(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)


class Measurement(Position):
    # Missing/disabled channels are null rather than the old -100 sentinel.
    smoke: float | None = Field(default=None, ge=0)
    gas: float | None = Field(default=None, ge=0)
    temperature: float | None = Field(default=None, ge=-273.15)
    uv: float | None = Field(default=None, ge=0)
    battery: float | None = Field(default=None, ge=0, le=100)


class DeviceState(Measurement):
    id: str
    riskLevel: RiskLevel
    received_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class MobileState(Position):
    id: str


class RiskEvent(BaseModel):
    id: int
    device: DeviceState
