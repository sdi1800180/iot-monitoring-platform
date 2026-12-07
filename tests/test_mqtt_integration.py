"""Opt-in broker/MySQL integration: MQTT_INTEGRATION=true python -m pytest ..."""
import json
import os
import time
import subprocess
import sys
from uuid import uuid4

import paho.mqtt.client as mqtt
import pytest
from fastapi.testclient import TestClient

from backend.database import configured_url
from backend.main import create_app


@pytest.mark.skipif(os.getenv("MQTT_INTEGRATION") != "true", reason="Real services not requested")
def test_broker_to_backend_to_mysql():
    device_id = f"mqtt-{uuid4().hex}"
    url = configured_url()
    with TestClient(create_app(url, mqtt_enabled=True)) as api:
        assert api.app.state.mqtt.ready.wait(10), "Backend did not subscribe"
        publisher = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
        publisher.connect(os.getenv("MQTT_HOST", "127.0.0.1"), int(os.getenv("MQTT_PORT", "1883")))
        publisher.loop_start()
        try:
            # A malformed message must not kill the consumer's network thread.
            publisher.publish(f"iot/{device_id}", "invalid-json", qos=1).wait_for_publish(5)
            payload = {"lat":37.98,"lon":23.73,"smoke":0.2,"gas":10,"temperature":25,"uv":3}
            publisher.publish(f"iot/{device_id}", json.dumps(payload), qos=1).wait_for_publish(5)
            publisher.publish(f"mobile/{device_id}", '{"lat":38,"lon":24}', qos=1).wait_for_publish(5)
            deadline = time.monotonic() + 10
            while time.monotonic() < deadline:
                if device_id in api.get("/iot").json() and device_id in api.get("/mobiles").json():
                    break
                time.sleep(0.05)
            assert api.get("/iot").json()[device_id]["riskLevel"] == "HIGH_RISK"
            assert api.get("/mobiles").json()[device_id]["lat"] == 38
        finally:
            publisher.disconnect()
            publisher.loop_stop()
    with TestClient(create_app(url, mqtt_enabled=False)) as restarted:
        matching = [event for event in restarted.get("/events").json()
                    if event["device"]["id"] == device_id]
        assert len(matching) == 1


@pytest.mark.skipif(os.getenv("MQTT_INTEGRATION") != "true", reason="Real services not requested")
def test_sensor_cli_publishes_all_scenarios():
    device_id = f"sim-{uuid4().hex}"
    with TestClient(create_app(configured_url(), mqtt_enabled=True)) as api:
        assert api.app.state.mqtt.ready.wait(10)
        result = subprocess.run([
            sys.executable, "-m", "simulators.sensor", "--device-id", device_id,
            "--scenario", "cycle", "--count", "3", "--interval", "0.1", "--seed", "42",
        ], capture_output=True, text=True, timeout=30)
        assert result.returncode == 0, result.stderr
        assert "[3]" in result.stdout
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            events = [event for event in api.get("/events").json() if event["device"]["id"] == device_id]
            if len(events) >= 2:
                break
            time.sleep(0.05)
        assert [event["device"]["riskLevel"] for event in events] == ["MEDIUM_RISK", "HIGH_RISK"]
        assert api.get("/iot").json()[device_id]["riskLevel"] == "HIGH_RISK"


@pytest.mark.skipif(os.getenv("MQTT_INTEGRATION") != "true", reason="Real services not requested")
def test_user_cli_receives_sensor_alert():
    user_id = f"user-{uuid4().hex}"
    sensor_id = f"sensor-{uuid4().hex}"
    with TestClient(create_app(configured_url(), mqtt_enabled=True)) as api:
        assert api.app.state.mqtt.ready.wait(10)
        user = subprocess.Popen([
            sys.executable, "-m", "simulators.user", "--user-id", user_id,
            "--lat", "37.98", "--lon", "23.73", "--duration", "4", "--interval", "1",
        ], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        try:
            deadline = time.monotonic() + 3
            while user_id not in api.get("/mobiles").json() and time.monotonic() < deadline:
                time.sleep(0.05)
            assert user_id in api.get("/mobiles").json()
            sensor = subprocess.run([
                sys.executable, "-m", "simulators.sensor", "--device-id", sensor_id,
                "--scenario", "high", "--count", "1",
            ], capture_output=True, text=True, timeout=15)
            assert sensor.returncode == 0, sensor.stderr
            stdout, stderr = user.communicate(timeout=10)
            assert user.returncode == 0, stderr
            alerts = [json.loads(line.removeprefix("ALERT ")) for line in stdout.splitlines() if line.startswith("ALERT ")]
            matching = [alert for alert in alerts if alert["sensor_id"] == sensor_id]
            assert len(matching) == 1
            assert matching[0]["risk_level"] == "HIGH_RISK"
            assert matching[0]["distance_meters"] == 0
        finally:
            if user.poll() is None:
                user.terminate()
                user.communicate(timeout=5)
