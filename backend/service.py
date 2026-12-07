"""Application logic; independent of HTTP so MQTT can reuse it later."""

from threading import RLock
from collections.abc import Callable
import logging
from backend.alerts import Alert, make_alert

from backend.database import EventRepository

from backend.models import DeviceState, Measurement, MobileState, Position, RiskEvent, RiskLevel
from backend.risk import evaluate_risk


class MonitorService:
    """Latest device state in memory; risk history in the database."""

    def __init__(self, repository: EventRepository, detector=None):
        self.repository = repository
        self.detector = detector
        self.alert_sink: Callable[[str, Alert], None] | None = None
        self._lock = RLock()
        self._devices: dict[str, DeviceState] = {}
        self._mobiles: dict[str, MobileState] = {}

    def ingest(self, device_id: str, reading: Measurement) -> DeviceState:
        risk = evaluate_risk(reading)
        state = DeviceState(id=device_id, riskLevel=risk, **reading.model_dump())
        with self._lock:
            if risk != RiskLevel.LOW:
                self.repository.save(state)
            self._devices[device_id] = state
            if self.detector is not None:
                try:
                    self.detector.observe(state)
                except Exception:
                    logging.getLogger(__name__).exception("Anomaly inference failed for %s", device_id)
            recipients = list(self._mobiles.values())
        if risk != RiskLevel.LOW and self.alert_sink is not None:
            for mobile in recipients:
                try:
                    self.alert_sink(mobile.id, make_alert(state, mobile))
                except Exception:
                    # The event is already committed; notification failure must not undo it.
                    logging.getLogger(__name__).error("Alert delivery failed for %s", mobile.id)
        return state

    def update_mobile(self, device_id: str, position: Position) -> MobileState:
        state = MobileState(id=device_id, **position.model_dump())
        with self._lock:
            self._mobiles[device_id] = state
        return state

    def devices(self) -> dict[str, DeviceState]:
        with self._lock:
            return dict(self._devices)

    def mobiles(self) -> dict[str, MobileState]:
        with self._lock:
            return dict(self._mobiles)

    def events(self) -> list[RiskEvent]:
        return self.repository.list()

    def anomalies(self) -> dict:
        with self._lock:
            return {"enabled": self.detector is not None,
                    "devices": {} if self.detector is None else {
                        device: dict(result) for device, result in self.detector.results.items()
                    }}
