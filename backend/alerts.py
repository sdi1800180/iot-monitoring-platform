"""Distances refer to the reporting sensor, not an estimated danger epicenter."""
from math import asin, cos, radians, sin, sqrt
from datetime import datetime
from pydantic import BaseModel
from backend.models import DeviceState, Position, RiskLevel


def distance_meters(first: Position, second: Position) -> float:
    lat1, lat2 = radians(first.lat), radians(second.lat)
    dlat = lat2 - lat1
    dlon = radians(second.lon - first.lon)
    value = sin(dlat / 2) ** 2 + cos(lat1) * cos(lat2) * sin(dlon / 2) ** 2
    return 6371000 * 2 * asin(sqrt(min(1, max(0, value))))


class Alert(BaseModel):
    sensor_id: str
    risk_level: RiskLevel
    distance_meters: float
    received_at: datetime


def make_alert(sensor: DeviceState, user: Position) -> Alert:
    return Alert(sensor_id=sensor.id, risk_level=sensor.riskLevel,
                 distance_meters=round(distance_meters(sensor, user), 1),
                 received_at=sensor.received_at)
