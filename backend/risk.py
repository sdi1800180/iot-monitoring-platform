"""Coursework rules, preserved for complete measurements; not safety guidance."""

from backend.models import Measurement, RiskLevel


def evaluate_risk(reading: Measurement) -> RiskLevel:
    smoke, gas, temperature, uv = (
        reading.smoke, reading.gas, reading.temperature, reading.uv
    )
    # An incomplete sample cannot be classified by the original four-input rules.
    if any(value is None for value in (smoke, gas, temperature, uv)):
        raise ValueError("Risk evaluation requires smoke, gas, temperature and uv")
    if (
        (smoke > 0.14 and gas > 9.15 and temperature < 50 and uv < 6)
        or (smoke < 0.14 and gas > 9.15 and temperature < 50 and uv < 6)
        or (smoke > 0.14 and gas > 9.15 and temperature > 50 and uv > 6)
    ):
        return RiskLevel.HIGH
    if smoke < 0.14 and gas < 9.15 and temperature > 50 and uv > 6:
        return RiskLevel.MEDIUM
    return RiskLevel.LOW
