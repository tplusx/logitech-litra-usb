"""Load Supervisor options and obtain broker credentials."""

import json
import re
import socket
from dataclasses import dataclass, field
from http.client import HTTPConnection, HTTPException
from ipaddress import ip_address
from pathlib import Path
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener


class ConfigError(ValueError):
    """Invalid or missing application configuration."""


class ServiceUnavailable(OSError):
    """The Supervisor has not supplied usable MQTT service details."""


def _integer(value, label: str, minimum: int, maximum: int) -> int:
    if type(value) is not int or not minimum <= value <= maximum:
        raise ConfigError(f"{label} must be a whole number between {minimum} and {maximum}")
    return value


def _text(value, label: str) -> str:
    if not isinstance(value, str) or "\0" in value:
        raise ConfigError(f"{label} must be text")
    return value


@dataclass(frozen=True)
class Broker:
    host: str
    port: int
    username: str = field(repr=False)
    password: str = field(repr=False)
    tls: bool = False

    @classmethod
    def parse(cls, host, port, username, password, tls=False):
        host = _text(host, "MQTT host").strip()
        if ":" in host:
            try:
                ip_address(host)
            except ValueError as error:
                raise ConfigError(
                    "Enter the MQTT IPv6 address without brackets or a port"
                ) from error
        elif (
            len(host) > 253
            or not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?\.?", host)
            or ".." in host
        ):
            raise ConfigError("MQTT host must be a hostname or IP address without a URL scheme")
        port = _integer(port, "MQTT port", 1, 65535)
        username = _text(username, "MQTT username")
        password = _text(password, "MQTT password")
        if password and not username:
            raise ConfigError("MQTT password requires a username")
        if type(tls) is not bool:
            raise ConfigError("MQTT TLS must be true or false")
        return cls(host, port, username, password, tls)


@dataclass(frozen=True)
class Settings:
    poll_seconds: int = 2
    scan_seconds: int = 3
    log_level: str = "info"
    discovery_prefix: str = "homeassistant"
    broker: Broker | None = None

    @classmethod
    def load(cls, path: Path):
        try:
            options = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as error:
            raise ConfigError("Could not read the app options as JSON") from error
        return cls.parse(options)

    @classmethod
    def parse(cls, options):
        if not isinstance(options, dict):
            raise ConfigError("App options must be an object")
        poll = _integer(options.get("poll_seconds", 2), "Light polling interval", 1, 60)
        scan = _integer(options.get("scan_seconds", 3), "USB scan interval", 1, 60)
        level = options.get("log_level", "info")
        if level not in ("debug", "info", "warning", "error"):
            raise ConfigError("Log level must be debug, info, warning or error")
        prefix = _text(options.get("discovery_prefix", "homeassistant"), "Discovery prefix")
        if not re.fullmatch(r"[A-Za-z0-9_-]+(?:/[A-Za-z0-9_-]+)*", prefix):
            raise ConfigError("MQTT discovery prefix must be a topic path without wildcards")

        host = _text(options.get("mqtt_host", ""), "MQTT host").strip()
        port = _integer(options.get("mqtt_port", 1883), "MQTT port", 1, 65535)
        username = _text(options.get("mqtt_username", ""), "MQTT username")
        password = _text(options.get("mqtt_password", ""), "MQTT password")
        tls = options.get("mqtt_tls", False)
        if type(tls) is not bool:
            raise ConfigError("MQTT TLS must be true or false")
        if not host and (username or password or tls or port != 1883):
            raise ConfigError("Set MQTT host to use manual broker options")
        broker = Broker.parse(host, port, username, password, tls) if host else None
        return cls(poll, scan, level, prefix, broker)


def supervisor_broker(token: str, socket_path: str = "") -> Broker:
    if not (socket_path or token):
        raise ConfigError(
            "Supervisor connection is missing. Configure a manual MQTT host if needed"
        )
    try:
        if socket_path:
            reply = _socket_service(socket_path)
        else:
            request = Request(
                "http://supervisor/services/mqtt", headers={"Authorization": f"Bearer {token}"}
            )
            # Keep older Supervisors' token on the internal network.
            opener = build_opener(ProxyHandler({}), _NoRedirect())
            with opener.open(request, timeout=3) as response:
                reply = json.load(response)
        data = reply["data"]
        if reply["result"] != "ok":
            raise ConfigError("The Supervisor did not report an available MQTT service")
        return Broker.parse(
            data["host"],
            data["port"],
            data.get("username", ""),
            data.get("password", ""),
            data.get("ssl", False),
        )
    except (OSError, HTTPException, LookupError, TypeError, ValueError) as error:
        raise ServiceUnavailable("Waiting for the Supervisor MQTT service") from error


class _SupervisorConnection(HTTPConnection):
    def __init__(self, socket_path: str):
        super().__init__("localhost", timeout=3)
        self.socket_path = socket_path

    def connect(self) -> None:
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect(self.socket_path)


def _socket_service(socket_path: str):
    connection = _SupervisorConnection(socket_path)
    try:
        connection.request("GET", "/services/mqtt")
        with connection.getresponse() as response:
            if response.status != 200:
                raise ServiceUnavailable("The Supervisor MQTT service is unavailable")
            return json.load(response)
    finally:
        connection.close()


class _NoRedirect(HTTPRedirectHandler):
    """Keep the Supervisor credential on the original request."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None
