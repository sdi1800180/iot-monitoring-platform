import pytest
from backend.alerts import distance_meters
from backend.database import EventRepository
from backend.models import Measurement, Position
from backend.service import MonitorService


def test_distance_units_and_same_point():
    origin = Position(lat=0, lon=0)
    assert distance_meters(origin, origin) == 0
    assert distance_meters(origin, Position(lat=0, lon=1)) == pytest.approx(111195, abs=1)


def test_alerts_only_after_committed_risk_event(tmp_path):
    repo = EventRepository(f"sqlite:///{tmp_path / 'alerts.db'}")
    repo.initialize()
    service = MonitorService(repo)
    alerts = []
    service.alert_sink = lambda user, alert: alerts.append((user, alert, len(service.events())))
    service.update_mobile("u1", Position(lat=37, lon=23))
    reading = Measurement(lat=37, lon=23, smoke=0.1, gas=1, temperature=25, uv=3)
    service.ingest("s1", reading)
    assert not alerts
    service.ingest("s1", reading.model_copy(update={"gas": 10}))
    assert len(alerts) == 1
    user, alert, committed_count = alerts[0]
    assert user == "u1" and alert.distance_meters == 0
    assert alert.risk_level == "HIGH_RISK" and committed_count == 1
    def fail(*args):
        raise RuntimeError("offline")
    service.alert_sink = fail
    service.ingest("s1", reading.model_copy(update={"gas": 10}))
    assert len(service.events()) == 2
    repo.close()
