"""MQTT transport: validated JSON messages feed the same service as HTTP."""

import logging
import os
import re
from threading import Event

import paho.mqtt.client as mqtt
from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError

from backend.models import Measurement, Position
from backend.service import MonitorService
from backend.alerts import Alert

logger = logging.getLogger(__name__)
TOPIC = re.compile(r"^(iot|mobile)/([A-Za-z0-9_-]{1,64})$")


def handle_message(service: MonitorService, topic: str, payload: bytes):
    match = TOPIC.fullmatch(topic)
    if not match:
        raise ValueError("Invalid device topic")
    if len(payload) > 4096:
        raise ValueError("Message exceeds 4096 bytes")
    kind, device_id = match.groups()
    if kind == "iot":
        service.ingest(device_id, Measurement.model_validate_json(payload))
    else:
        service.update_mobile(device_id, Position.model_validate_json(payload))


class MQTTIngestor:
    def __init__(self, service: MonitorService):
        self.service = service
        self.ready = Event()
        self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
        self.client.on_connect = self._on_connect
        self.client.on_disconnect = self._on_disconnect
        self.client.on_subscribe = self._on_subscribe
        self.client.on_message = self._on_message
        self.client.reconnect_delay_set(min_delay=1, max_delay=30)

    def start(self):
        self.service.alert_sink = self.publish_alert
        self.client.connect_async(
            os.getenv("MQTT_HOST", "127.0.0.1"),
            int(os.getenv("MQTT_PORT", "1883")), keepalive=30,
        )
        self.client.loop_start()

    def stop(self):
        self.service.alert_sink = None
        self.client.disconnect()
        self.client.loop_stop()
        self.ready.clear()

    def publish_alert(self, user_id: str, alert: Alert):
        # Do not wait for acknowledgement here: ingestion runs on this network thread.
        info = self.client.publish(f"mobile/{user_id}/alerts", alert.model_dump_json(), qos=1, retain=False)
        if info.rc != mqtt.MQTT_ERR_SUCCESS:
            raise RuntimeError("MQTT alert could not be queued")

    def _on_connect(self, client, userdata, flags, reason_code, properties):
        if reason_code.is_failure:
            logger.warning("MQTT connection rejected: %s", reason_code)
            return
        # Re-subscribe on every connection, including after a broker restart.
        result, _ = client.subscribe([("iot/+", 1), ("mobile/+", 1)])
        if result != mqtt.MQTT_ERR_SUCCESS:
            logger.error("MQTT subscription request failed")

    def _on_subscribe(self, client, userdata, mid, reason_codes, properties):
        if reason_codes and all(not code.is_failure for code in reason_codes):
            self.ready.set()
            logger.info("MQTT subscriptions ready")

    def _on_disconnect(self, client, userdata, flags, reason_code, properties):
        self.ready.clear()

    def _on_message(self, client, userdata, message):
        try:
            handle_message(self.service, message.topic, message.payload)
        except (ValueError, ValidationError):
            logger.warning("Rejected invalid MQTT message on %s", message.topic)
        except SQLAlchemyError:
            # Keep the network thread alive; this milestone has no durable retry queue.
            logger.error("Could not persist MQTT reading on %s", message.topic)
