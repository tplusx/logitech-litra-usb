"""Home Assistant MQTT discovery and clean-session MQTT 5 command ingestion."""

import json
import logging
from dataclasses import dataclass
from queue import Empty, Full, Queue
from time import monotonic

from . import __version__
from .config import Broker
from .light import MAX_COMMAND_BYTES, Capabilities, LightState

LOG = logging.getLogger(__name__)


@dataclass(frozen=True)
class ReceivedCommand:
    key: str
    payload: bytes
    session: int
    received_at: float


class MqttBridge:
    def __init__(self, mqtt, broker: Broker, installation: str, prefix: str):
        self.mqtt = mqtt
        self.broker = broker
        self.prefix = prefix
        self.root = f"litra_usb/{installation}"
        self.bridge_status = f"{self.root}/availability"
        self.ha_status = f"{prefix}/status"
        self.session = None
        self.births = 0
        self._last_session = 0
        self._connection_warned = False
        self._commands = Queue(maxsize=64)
        self.client = mqtt.Client(
            mqtt.CallbackAPIVersion.VERSION2,
            client_id=f"litra-usb-{installation}",
            protocol=mqtt.MQTTv5,
        )
        if broker.username:
            self.client.username_pw_set(broker.username, broker.password)
        if broker.tls:
            self.client.tls_set()
        self.client.will_set(self.bridge_status, "offline", qos=1, retain=True)
        self.client.reconnect_delay_set(min_delay=1, max_delay=30)
        self.client.max_queued_messages_set(256)
        self.client.on_connect = self._on_connect
        self.client.on_connect_fail = self._on_connect_fail
        self.client.on_subscribe = self._on_subscribe
        self.client.on_disconnect = self._on_disconnect
        self.client.on_message = self._on_message

    def start(self) -> None:
        self.client.connect_async(
            self.broker.host, self.broker.port, keepalive=15, clean_start=True
        )
        self.client.loop_start()

    def _on_connect(self, client, userdata, flags, reason_code, properties):
        if reason_code.is_failure:
            LOG.warning("MQTT connection refused (%s). Check the broker settings", reason_code)
            return
        # Suppress stored commands on subscription and preserve the retain bit for live messages.
        options = self.mqtt.SubscribeOptions(qos=0, retainAsPublished=True, retainHandling=2)
        result, _ = client.subscribe([(f"{self.root}/+/set", options), (self.ha_status, options)])
        if result != self.mqtt.MQTT_ERR_SUCCESS:
            LOG.warning("Could not subscribe to MQTT topics")

    def _on_connect_fail(self, client, userdata):
        if not self._connection_warned:
            LOG.warning("Could not reach the MQTT broker. Retrying automatically")
            self._connection_warned = True

    def _on_subscribe(self, client, userdata, mid, reason_codes, properties):
        if len(reason_codes) != 2 or any(code.is_failure for code in reason_codes):
            LOG.error("MQTT topic subscription refused. Check the broker's access rules")
            return
        self._last_session += 1
        self._connection_warned = False
        self.session = self._last_session
        LOG.info("MQTT connected")

    def _on_disconnect(self, client, userdata, flags, reason_code, properties):
        self.session = None
        if reason_code.is_failure:
            LOG.warning("MQTT disconnected (%s). Reconnecting automatically", reason_code)

    def _on_message(self, client, userdata, message):
        if message.topic == self.ha_status:
            if message.payload == b"online":
                self.births += 1
            return
        if self.session is None or message.retain or len(message.payload) > MAX_COMMAND_BYTES:
            return
        key = message.topic.removeprefix(f"{self.root}/").removesuffix("/set")
        try:
            self._commands.put_nowait(
                ReceivedCommand(key, message.payload, self.session, monotonic())
            )
        except Full:
            LOG.debug("MQTT command queue full")

    def next_command(self) -> ReceivedCommand | None:
        try:
            return self._commands.get_nowait()
        except Empty:
            return None

    def _publish(self, topic: str, payload: str | dict, qos: int = 0) -> bool:
        if self.session is None:
            return False
        if isinstance(payload, dict):
            payload = json.dumps(payload, separators=(",", ":"))
        result = self.client.publish(topic, payload, qos=qos, retain=True)
        return result.rc == self.mqtt.MQTT_ERR_SUCCESS

    def announce(self, key: str, caps: Capabilities, state: LightState) -> bool:
        base = f"{self.root}/{key}"
        config = {
            "name": None,
            "unique_id": key,
            "default_entity_id": "light.litra_glow",
            "schema": "json",
            "command_topic": f"{base}/set",
            "state_topic": f"{base}/state",
            "retain": False,
            "availability": [{"topic": self.bridge_status}, {"topic": f"{base}/availability"}],
            "availability_mode": "all",
            "supported_color_modes": ["color_temp"],
            "color_temp_kelvin": True,
            "min_kelvin": caps.min_kelvin,
            "max_kelvin": caps.max_kelvin,
            "device": {
                "identifiers": [key],
                "name": f"Logitech {caps.model}",
                "manufacturer": "Logitech",
                "model": caps.model,
            },
            "origin": {"name": "Logitech Litra USB", "sw_version": __version__},
        }
        return (
            self._publish(f"{self.prefix}/light/{key}/config", config)
            and self.state(key, caps, state)
            and self.availability(key, True)
        )

    def state(self, key: str, caps: Capabilities, state: LightState) -> bool:
        return self._publish(f"{self.root}/{key}/state", state.payload(caps))

    def availability(self, key: str, online: bool) -> bool:
        return self._publish(f"{self.root}/{key}/availability", "online" if online else "offline")

    def online(self) -> bool:
        return self._publish(self.bridge_status, "online")

    def stop(self) -> None:
        acknowledged = False
        if self.session is not None:
            try:
                result = self.client.publish(self.bridge_status, "offline", qos=1, retain=True)
                result.wait_for_publish(2)
                acknowledged = result.is_published()
            except RuntimeError, ValueError:
                LOG.debug("MQTT offline message was not acknowledged")
        if acknowledged:
            self.client.disconnect()
        else:
            reason = self.mqtt.ReasonCode(
                self.mqtt.PacketTypes.DISCONNECT, "Disconnect with will message"
            )
            self.client.disconnect(reasoncode=reason)
        self.client.loop_stop()
