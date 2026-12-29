"""Publish one-shot scenarios from the dashboard or command line."""

from __future__ import annotations

import argparse
import time

from .common import connect_client, event_payload, make_client, now_iso, publish_json


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scenario", choices=["motion", "intrusion", "fire", "smoke-clear", "power-loss", "power-restore", "robot-start", "robot-stop"])
    client = make_client("demo-scenario")
    connect_client(client)
    scenario = parser.parse_args().scenario
    if scenario == "motion":
        topic, payload, qos = "home/living-room/sensors/motion", {"detected": True, "time": now_iso()}, 1
    elif scenario == "intrusion":
        publish_json(client, "home/mode/anti-theft/set", {"armed": True, "time": now_iso()}, qos=1)
        time.sleep(0.5)
        topic, payload, qos = "home/living-room/sensors/motion", {"detected": True, "time": now_iso()}, 1
    elif scenario == "fire":
        topic, payload, qos = "home/living-room/sensors/smoke", {"detected": True, "smoke_ppm": 420, "temperature": 68.0, **event_payload("simulated_fire")}, 1
    elif scenario == "smoke-clear":
        topic, payload, qos = "home/living-room/sensors/smoke", {"detected": False, "smoke_ppm": 0, **event_payload("smoke_cleared")}, 1
    elif scenario in {"power-loss", "power-restore"}:
        lost = scenario == "power-loss"
        topic, payload, qos = "home/power/status", event_payload("mains_power_lost" if lost else "mains_power_restored", mains="off" if lost else "on", backup_battery="on"), 1
    else:
        topic, payload, qos = "home/devices/robot/command", {"action": "start" if scenario == "robot-start" else "stop", "time": now_iso()}, 1
    info = publish_json(client, topic, payload, qos=qos, retain=scenario in {"fire", "smoke-clear", "power-loss", "power-restore"})
    info.wait_for_publish(timeout=5)
    print(f"Published scenario '{scenario}' to {topic} at QoS {qos}")
    client.loop_stop()
    client.disconnect()


if __name__ == "__main__":
    main()
