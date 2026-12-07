import pytest
from fastapi.testclient import TestClient

from backend.main import create_app


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(f"sqlite:///{tmp_path / 'test.db'}")) as instance:
        yield instance


def reading(**overrides):
    return {
        "lat": 37.98, "lon": 23.73, "smoke": 0.1, "gas": 1,
        "temperature": 25, "uv": 3, "battery": 90, **overrides,
    }


@pytest.mark.parametrize("values,level,count", [
    ({}, "LOW_RISK", 0),
    ({"gas": 10}, "HIGH_RISK", 1),
    ({"smoke": 0.2, "gas": 10}, "HIGH_RISK", 1),
    ({"smoke": 0.2, "gas": 10, "temperature": 60, "uv": 7}, "HIGH_RISK", 1),
    ({"temperature": 60, "uv": 7}, "MEDIUM_RISK", 1),
    ({"smoke": 0.14, "gas": 9.15, "temperature": 50, "uv": 6}, "LOW_RISK", 0),
])
def test_ingestion_and_event_history(client, values, level, count):
    response = client.post("/iot/sensor-1/measurements", json=reading(**values))
    assert response.status_code == 201
    assert response.json()["riskLevel"] == level
    assert client.get("/iot").json()["sensor-1"] == response.json()
    assert len(client.get("/events").json()) == count


@pytest.mark.parametrize("values", [
    {"lat": 91}, {"battery": 101}, {"smoke": -100}, {"gas": None},
    {"uv": None}, {"unexpected": 1},
])
def test_invalid_or_incomplete_readings_do_not_change_state(client, values):
    assert client.post("/iot/s1/measurements", json=reading(**values)).status_code == 422
    assert client.get("/iot").json() == {}
    assert client.get("/events").json() == []


def test_latest_state_does_not_replace_event_snapshot(client):
    client.post("/iot/s1/measurements", json=reading(gas=10))
    client.post("/iot/s1/measurements", json=reading())
    assert client.get("/iot").json()["s1"]["riskLevel"] == "LOW_RISK"
    assert client.get("/events").json()[0]["device"]["gas"] == 10


def test_mobile_location_is_updated(client):
    for lat in (37, 38):
        assert client.put("/mobiles/m1", json={"lat": lat, "lon": 23}).status_code == 200
    assert client.get("/mobiles").json() == {"m1": {"id": "m1", "lat": 38, "lon": 23}}


def test_app_instances_have_independent_state(client, tmp_path):
    client.post("/iot/s1/measurements", json=reading())
    with TestClient(create_app(f"sqlite:///{tmp_path / 'other.db'}")) as other:
        assert other.get("/iot").json() == {}


def test_events_survive_restart_with_utc_timestamp_and_unique_ids(tmp_path):
    url = f"sqlite:///{tmp_path / 'persistent.db'}"
    with TestClient(create_app(url)) as first:
        response = first.post("/iot/s1/measurements", json=reading(gas=10))
        original = response.json()
    with TestClient(create_app(url)) as restarted:
        assert restarted.get("/iot").json() == {}
        events = restarted.get("/events").json()
        assert events == [{"id": 1, "device": original}]
        restarted.post("/iot/s2/measurements", json=reading(temperature=60, uv=7))
        assert [event["id"] for event in restarted.get("/events").json()] == [1, 2]


def test_database_failure_returns_503_without_updating_device(client, monkeypatch):
    from sqlalchemy.exc import OperationalError

    def fail(state):
        raise OperationalError("insert", {}, Exception("unavailable"))

    monkeypatch.setattr(client.app.state.service.repository, "save", fail)
    response = client.post("/iot/s1/measurements", json=reading(gas=10))
    assert response.status_code == 503
    assert response.json() == {"detail": "Database unavailable"}
    assert client.get("/iot").json() == {}
