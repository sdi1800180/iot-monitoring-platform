"""Publish a continuous synthetic sequence for the optional ML experiment."""
import argparse
import os
import sys
import time
from threading import Event

from dotenv import load_dotenv
import paho.mqtt.client as mqtt

from backend.models import Measurement
from ml.data import FEATURES, sequence
from simulators.sensor import device_id, positive_seconds


def main(argv=None):
    load_dotenv()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--device-id', type=device_id, default='ml-sensor-1')
    parser.add_argument('--scenario', choices=['normal','spike','drift','stuck'], default='normal')
    parser.add_argument('--count', type=int, default=64)
    parser.add_argument('--interval', type=positive_seconds, default=1)
    parser.add_argument('--seed', type=int, default=707)
    parser.add_argument('--host', default=os.getenv('MQTT_HOST','127.0.0.1'))
    parser.add_argument('--port', type=int, default=int(os.getenv('MQTT_PORT','1883')))
    args = parser.parse_args(argv)
    if args.count < 16 or not 1 <= args.port <= 65535:
        parser.error('count must be at least 16 and port must be 1–65535')
    values = sequence(args.seed, length=args.count, anomaly=args.scenario)
    ready = Event()
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    def on_connect(client, userdata, flags, reason_code, properties):
        if not reason_code.is_failure:
            ready.set()
    def on_disconnect(client, userdata, flags, reason_code, properties):
        ready.clear()
    client.on_connect, client.on_disconnect = on_connect, on_disconnect
    try:
        client.connect_async(args.host, args.port, keepalive=30)
        client.loop_start()
        for index, row in enumerate(values):
            if not ready.wait(10):
                raise TimeoutError('MQTT unavailable')
            reading = Measurement(lat=37.98,lon=23.73,battery=95,
                                  **{name:float(number) for name,number in zip(FEATURES,row)})
            message = client.publish(f'iot/{args.device_id}',reading.model_dump_json(),qos=1,retain=False)
            if message.rc != mqtt.MQTT_ERR_SUCCESS:
                raise RuntimeError('Publish failed')
            message.wait_for_publish(10)
            if not message.is_published():
                raise TimeoutError('No broker acknowledgement')
            print(f'[{index+1}/{args.count}] {args.scenario} {reading.model_dump_json()}',flush=True)
            if index+1 < args.count:
                time.sleep(args.interval)
    except KeyboardInterrupt:
        return 0
    except (OSError,ValueError,RuntimeError,TimeoutError) as exc:
        print(f'Simulator error: {exc}',file=sys.stderr)
        return 1
    finally:
        client.disconnect()
        client.loop_stop()
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
