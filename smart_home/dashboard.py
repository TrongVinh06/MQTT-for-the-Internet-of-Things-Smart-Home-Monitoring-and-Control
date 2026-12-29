"""Local web dashboard and MQTT notification subscriber."""

from __future__ import annotations

import threading
from collections import deque
from pathlib import Path

from flask import Flask, jsonify, request, send_from_directory

from .common import connect_client, event_payload, make_client, now_iso, parse_payload, publish_json


WEB_DIR = Path(__file__).resolve().parent / "web"
app = Flask(__name__)
state_lock = threading.Lock()
latest: dict[str, dict] = {}
events: deque[dict] = deque(maxlen=50)
seen_event_ids: deque[str] = deque(maxlen=200)
mqtt_client = make_client("smart-home-dashboard", "home/status/dashboard/availability")


def on_connect(client, userdata, flags, reason_code, properties) -> None:
    if reason_code.is_failure:
        print(f"Dashboard MQTT connection failed: {reason_code}")
        return
    client.subscribe("home/#", qos=1)


def on_message(client, userdata, msg) -> None:
    data = parse_payload(msg.payload)
    send_alert = None
    with state_lock:
        latest[msg.topic] = data
        if msg.topic.startswith("home/alerts/"):
            event_id = str(data.get("event_id", ""))
            if not event_id or event_id not in seen_event_ids:
                events.appendleft({"topic": msg.topic, **data})
                if event_id:
                    seen_event_ids.append(event_id)
                send_alert = data.get("message", msg.topic)
    if send_alert:
        print(f"[PHONE ALERT] {send_alert}")
        from .common import notify_phone
        notify_phone(str(send_alert))


mqtt_client.on_connect = on_connect
mqtt_client.on_message = on_message


@app.get("/")
def index():
    return send_from_directory(WEB_DIR, "index.html")


@app.get("/assets/<path:filename>")
def asset(filename: str):
    return send_from_directory(WEB_DIR / "assets", filename)


@app.get("/api/state")
def api_state():
    with state_lock:
        return jsonify({"topics": latest, "events": list(events)})


@app.post("/api/action")
def api_action():
    data = request.get_json(silent=True) or {}
    action = str(data.get("action", ""))
    if action == "anti_theft":
        publish_json(mqtt_client, "home/mode/anti-theft/set", {"armed": bool(data.get("armed")), "time": now_iso()}, qos=1)
    elif action == "motion":
        publish_json(mqtt_client, "home/living-room/sensors/motion", {"detected": bool(data.get("detected")), "time": now_iso()}, qos=1)
    elif action in {"fire", "smoke_clear"}:
        detected = action == "fire"
        publish_json(mqtt_client, "home/living-room/sensors/smoke", {"detected": detected, "smoke_ppm": 420 if detected else 0, **event_payload("simulated_fire" if detected else "smoke_cleared")}, qos=1, retain=True)
    elif action == "power":
        lost = bool(data.get("lost"))
        publish_json(mqtt_client, "home/power/status", event_payload("mains_power_lost" if lost else "mains_power_restored", mains="off" if lost else "on", backup_battery="on"), qos=1, retain=True)
    elif action == "robot":
        publish_json(mqtt_client, "home/devices/robot/command", {"action": "start" if data.get("start") else "stop", "time": now_iso()}, qos=1)
    elif action in {"temperature", "humidity"}:
        try:
            value = float(data.get("value"))
        except (TypeError, ValueError):
            return jsonify({"error": "value must be a number"}), 400
        sensor = "temperature" if action == "temperature" else "humidity"
        unit = "C" if sensor == "temperature" else "%"
        publish_json(mqtt_client, f"home/living-room/sensors/{sensor}", {"value": value, "unit": unit, "time": now_iso()}, qos=0)
    elif action == "siren_off":
        publish_json(mqtt_client, "home/devices/siren/command", {"on": False, "reason": "dashboard control", "time": now_iso()}, qos=1)
    else:
        return jsonify({"error": "unknown action"}), 400
    return jsonify({"ok": True})


def main() -> None:
    import os

    connect_client(mqtt_client)
    publish_json(mqtt_client, "home/status/dashboard/availability", {"status": "online", "time": now_iso()}, qos=1, retain=True)
    host = os.getenv("DASHBOARD_HOST", "127.0.0.1")
    port = int(os.getenv("DASHBOARD_PORT", "5000"))
    print(f"Dashboard: http://{host}:{port}")
    print("For phone access on a trusted Wi-Fi only, set DASHBOARD_HOST=0.0.0.0 and open your PC LAN address.")
    app.run(host=host, port=port, debug=False, use_reloader=False, threaded=True)


if __name__ == "__main__":
    main()
