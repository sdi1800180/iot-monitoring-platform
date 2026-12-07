import pytest
from backend.database import EventRepository
from backend.service import MonitorService
from backend.mqtt import handle_message


@pytest.fixture
def service(tmp_path):
    repository = EventRepository(f"sqlite:///{tmp_path / 'mqtt.db'}")
    repository.initialize()
    yield MonitorService(repository)
    repository.close()


def test_mqtt_ingestion_uses_risk_and_persistence(service):
    handle_message(service, "iot/s1", b'{"lat":37,"lon":23,"smoke":0.2,"gas":10,"temperature":25,"uv":3}')
    assert service.devices()["s1"].riskLevel == "HIGH_RISK"
    assert service.events()[0].device.id == "s1"
    handle_message(service, "mobile/u1", b'{"lat":38,"lon":24}')
    assert service.mobiles()["u1"].lat == 38


@pytest.mark.parametrize("topic,payload", [
    ("iot/invalid/id", b'{}'), ("iot/bad id", b'{}'),
    ("iot/s1", b'not-json'), ("iot/s1", b'\xff'),
    ("iot/s1", b'{"lat":91,"lon":23}'),
    ("mobile/u1", b'{"lat":37,"lon":23,"extra":1}'),
    ("iot/s1", b'x' * 4097),
])
def test_invalid_mqtt_messages_leave_no_state(service, topic, payload):
    with pytest.raises(ValueError):
        handle_message(service, topic, payload)
    assert not service.devices()
    assert not service.mobiles()
    assert not service.events()
