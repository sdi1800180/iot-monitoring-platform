"""Opt-in real MySQL test. Uses an isolated database/schema supplied by the caller."""

import os
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from backend.main import create_app


@pytest.mark.skipif(not os.getenv("MYSQL_TEST_URL"), reason="MYSQL_TEST_URL not configured")
def test_mysql_event_survives_restart():
    url = os.environ["MYSQL_TEST_URL"]
    device_id = f"test-{uuid4().hex}"
    with TestClient(create_app(url)) as first:
        response = first.post(f"/iot/{device_id}/measurements", json={
            "lat": 37.98, "lon": 23.73, "smoke": 0.2, "gas": 10,
            "temperature": 25, "uv": 3,
        })
        assert response.status_code == 201
        original = response.json()
        assert first.get("/health").json()["storage"] == "mysql"
    with TestClient(create_app(url)) as restarted:
        matching = [event for event in restarted.get("/events").json()
                    if event["device"]["id"] == device_id]
        assert len(matching) == 1
        assert matching[0]["device"] == original
