"""Shared MQTT, environment, serialization, and notification helpers."""

from __future__ import annotations

import json
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from paho.mqtt import client as mqtt


ROOT = Path(__file__).resolve().parent.parent


def load_dotenv(path: Path = ROOT / ".env") -> None:
    """Load simple KEY=VALUE lines without overriding existing environment."""
    if not path.exists():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


load_dotenv()


def env_float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, default))
    except ValueError:
        return default


def make_client(client_id: str, will_topic: str | None = None) -> mqtt.Client:
    client = mqtt.Client(
        callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
        client_id=client_id,
        protocol=mqtt.MQTTv5,
    )
    role = next((name for prefix, name in (
        ("sensor-simulator", "SENSOR"),
        ("home-controller", "CONTROLLER"),
        ("device-simulator", "DEVICE"),
        ("smart-home-dashboard", "DASHBOARD"),
        ("robot-scheduler", "ROBOT"),
        ("terminal-monitor", "DASHBOARD"),
        ("qos-lab-", "DEMO"),
        ("demo-scenario", "DEMO"),
    ) if client_id.startswith(prefix)), "")
    username = os.getenv(f"MQTT_{role}_USERNAME", "") if role else ""
    password = os.getenv(f"MQTT_{role}_PASSWORD", "") if role else ""
    username = username or os.getenv("MQTT_USERNAME", "")
    password = password or os.getenv("MQTT_PASSWORD", "")
    if username:
        client.username_pw_set(username, password or None)
    if os.getenv("MQTT_TLS", "false").lower() in {"1", "true", "yes", "on"}:
        ca_cert = os.getenv("MQTT_CA_CERT", "")
        if not ca_cert:
            raise ValueError("MQTT_TLS=true requires MQTT_CA_CERT in .env")
        client.tls_set(ca_certs=ca_cert)
    if will_topic:
        will = json.dumps({"status": "offline", "client": client_id, "time": now_iso()})
        client.will_set(will_topic, will, qos=1, retain=True)
    return client


def connect_client(client: mqtt.Client) -> None:
    host = os.getenv("MQTT_HOST", "127.0.0.1")
    port = int(os.getenv("MQTT_PORT", "1883"))
    client.connect(host, port, keepalive=30)
    client.loop_start()


def publish_json(
    client: mqtt.Client,
    topic: str,
    payload: dict[str, Any],
    qos: int = 1,
    retain: bool = False,
) -> mqtt.MQTTMessageInfo:
    return client.publish(topic, json.dumps(payload, separators=(",", ":")), qos=qos, retain=retain)


def parse_payload(raw: bytes | str) -> dict[str, Any]:
    try:
        result = json.loads(raw.decode("utf-8") if isinstance(raw, bytes) else raw)
        return result if isinstance(result, dict) else {"value": result}
    except (UnicodeDecodeError, json.JSONDecodeError):
        return {"value": raw.decode("utf-8", errors="replace") if isinstance(raw, bytes) else str(raw)}


def now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def event_payload(event: str, **details: Any) -> dict[str, Any]:
    return {"event_id": str(uuid.uuid4()), "event": event, "time": now_iso(), **details}


def notify_phone(message: str) -> None:
    """Send optional Telegram notification; otherwise leave a clear console record."""
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.getenv("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat_id:
        print(f"[PHONE ALERT - demo/local] {message}")
        return
    # Optional integration uses the standard library; failures never stop automation.
    from urllib.parse import urlencode
    from urllib.request import Request, urlopen

    url = f"https://api.telegram.org/bot{token}/sendMessage"
    body = urlencode({"chat_id": chat_id, "text": message}).encode("utf-8")
    try:
        request = Request(url, data=body, method="POST")
        with urlopen(request, timeout=5) as response:
            if response.status >= 300:
                print(f"Telegram notification failed: HTTP {response.status}")
    except Exception as exc:  # noqa: BLE001 - notification must not stop local automation
        print(f"Telegram notification failed: {exc}")
