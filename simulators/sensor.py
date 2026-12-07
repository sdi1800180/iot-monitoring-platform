"""Synthetic sensor readings for exercising the coursework pipeline."""

import argparse
import math
import os
import random
import re
import sys
import time
from threading import Event

from dotenv import load_dotenv
import paho.mqtt.client as mqtt

from backend.models import Measurement


def make_reading(scenario: str, lat: float, lon: float, rng: random.Random) -> Measurement:
    # Ranges stay clear of coursework thresholds; values are synthetic, not calibrated.
    ranges = {
        "low": ((0.02, 0.1), (1, 5), (20, 35), (1, 4)),
        "medium": ((0.02, 0.1), (1, 5), (55, 65), (7, 9)),
        "high": ((0.2, 0.3), (10, 12), (55, 65), (7, 9)),
    }
    smoke, gas, temperature, uv = [round(rng.uniform(*bounds), 4) for bounds in ranges[scenario]]
    return Measurement(lat=lat, lon=lon, smoke=smoke, gas=gas,
                       temperature=temperature, uv=uv, battery=95)


def positive_seconds(value):
    number = float(value)
    if not math.isfinite(number) or number <= 0:
        raise argparse.ArgumentTypeError("must be finite and greater than zero")
    return number


def nonnegative_int(value):
    number = int(value)
    if number < 0:
        raise argparse.ArgumentTypeError("must be zero or greater")
    return number


def device_id(value):
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", value):
        raise argparse.ArgumentTypeError("use 1–64 letters, digits, underscores or hyphens")
    return value


def main(argv=None):
    load_dotenv()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--device-id", type=device_id, default="sensor-1")
    parser.add_argument("--scenario", choices=["low", "medium", "high", "cycle"], default="cycle")
    parser.add_argument("--interval", type=positive_seconds, default=10.0, help="seconds between readings")
    parser.add_argument("--count", type=nonnegative_int, default=0, help="0 runs until Ctrl+C")
    parser.add_argument("--lat", type=float, default=37.98)
    parser.add_argument("--lon", type=float, default=23.73)
    parser.add_argument("--seed", type=int, default=None)
    parser.add_argument("--host", default=os.getenv("MQTT_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.getenv("MQTT_PORT", "1883")))
    args = parser.parse_args(argv)
    rng = random.Random(args.seed)
    try:
        make_reading("low", args.lat, args.lon, rng)  # Validate coordinates before connecting.
    except ValueError as exc:
        parser.error(str(exc))
    if not 1 <= args.port <= 65535:
        parser.error("port must be between 1 and 65535")
    connected = Event()
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)

    def on_connect(client, userdata, flags, reason_code, properties):
        if not reason_code.is_failure:
            connected.set()

    def on_disconnect(client, userdata, flags, reason_code, properties):
        connected.clear()

    client.on_connect = on_connect
    client.on_disconnect = on_disconnect
    client.reconnect_delay_set(1, 10)
    topic = f"iot/{args.device_id}"
    try:
        client.connect_async(args.host, args.port, keepalive=30)
        client.loop_start()
        sent = 0
        while args.count == 0 or sent < args.count:
            if not connected.wait(10):
                raise TimeoutError("MQTT connection unavailable after 10 seconds")
            scenario = ("low", "medium", "high")[sent % 3] if args.scenario == "cycle" else args.scenario
            reading = make_reading(scenario, args.lat, args.lon, rng)
            info = client.publish(topic, reading.model_dump_json(), qos=1, retain=False)
            if info.rc != mqtt.MQTT_ERR_SUCCESS:
                raise RuntimeError(f"MQTT publish failed: {info.rc}")
            info.wait_for_publish(timeout=10)
            if not info.is_published():
                raise TimeoutError("Broker did not acknowledge the reading")
            sent += 1
            print(f"[{sent}] scenario={scenario} topic={topic} {reading.model_dump_json()}", flush=True)
            if args.count == 0 or sent < args.count:
                time.sleep(args.interval)
    except KeyboardInterrupt:
        print("Simulator stopped.", flush=True)
        return 0
    except (OSError, RuntimeError, TimeoutError, ValueError) as exc:
        print(f"Simulator error: {exc}", file=sys.stderr)
        return 1
    finally:
        client.disconnect()
        client.loop_stop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
