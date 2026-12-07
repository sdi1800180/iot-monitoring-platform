"""Publish a user's fixed location and print received MQTT risk alerts."""
import argparse
import os
import sys
import time
from threading import Event

from dotenv import load_dotenv
import paho.mqtt.client as mqtt

from backend.alerts import Alert
from backend.models import Position
from simulators.sensor import device_id, positive_seconds


def main(argv=None):
    load_dotenv()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--user-id", type=device_id, default="user-1")
    parser.add_argument("--lat", type=float, default=37.981)
    parser.add_argument("--lon", type=float, default=23.731)
    parser.add_argument("--interval", type=positive_seconds, default=10.0)
    parser.add_argument("--duration", type=positive_seconds, default=None, help="optional total run time in seconds")
    parser.add_argument("--host", default=os.getenv("MQTT_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.getenv("MQTT_PORT", "1883")))
    args = parser.parse_args(argv)
    try:
        position = Position(lat=args.lat, lon=args.lon)
    except ValueError as exc:
        parser.error(str(exc))
    if not 1 <= args.port <= 65535:
        parser.error("port must be between 1 and 65535")
    ready = Event()
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)

    def on_connect(client, userdata, flags, reason_code, properties):
        if not reason_code.is_failure:
            client.subscribe(f"mobile/{args.user_id}/alerts", qos=1)

    def on_subscribe(client, userdata, mid, reason_codes, properties):
        if reason_codes and all(not code.is_failure for code in reason_codes):
            ready.set()

    def on_disconnect(client, userdata, flags, reason_code, properties):
        ready.clear()

    def on_message(client, userdata, message):
        try:
            alert = Alert.model_validate_json(message.payload)
            print(f"ALERT {alert.model_dump_json()}", flush=True)
        except ValueError:
            print("Ignored invalid alert", file=sys.stderr, flush=True)

    client.on_connect = on_connect
    client.on_subscribe = on_subscribe
    client.on_disconnect = on_disconnect
    client.on_message = on_message
    client.reconnect_delay_set(1, 10)
    try:
        client.connect_async(args.host, args.port, keepalive=30)
        client.loop_start()
        started = time.monotonic()
        while args.duration is None or time.monotonic() - started < args.duration:
            if not ready.wait(10):
                raise TimeoutError("MQTT subscription unavailable after 10 seconds")
            info = client.publish(f"mobile/{args.user_id}", position.model_dump_json(), qos=1, retain=False)
            if info.rc != mqtt.MQTT_ERR_SUCCESS:
                raise RuntimeError("Location publish failed")
            info.wait_for_publish(10)
            if not info.is_published():
                raise TimeoutError("Location was not acknowledged")
            print(f"LOCATION user={args.user_id} {position.model_dump_json()}", flush=True)
            remaining = args.interval if args.duration is None else min(args.interval, max(0, args.duration - (time.monotonic() - started)))
            time.sleep(remaining)
    except KeyboardInterrupt:
        print("User simulator stopped.", flush=True)
    except (OSError, RuntimeError, TimeoutError, ValueError) as exc:
        print(f"User simulator error: {exc}", file=sys.stderr)
        return 1
    finally:
        client.disconnect()
        client.loop_stop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
