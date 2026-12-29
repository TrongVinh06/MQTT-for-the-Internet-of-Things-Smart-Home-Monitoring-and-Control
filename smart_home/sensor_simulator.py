"""Publish simulated sensor readings and provide an interactive event console."""

from __future__ import annotations

import argparse
import os
import queue
import random
import threading
import time

from .common import connect_client, event_payload, make_client, now_iso, publish_json


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--interval", type=float, default=3.0, help="telemetry interval in seconds")
    parser.add_argument("--room", default="living-room")
    args = parser.parse_args()
    prefix = f"home/{args.room}/sensors"
    client = make_client("sensor-simulator", "home/status/sensor-simulator/availability")
    connect_client(client)
    publish_json(client, "home/status/sensor-simulator/availability", {"status": "online", "time": now_iso()}, retain=True)
    commands: queue.Queue[str] = queue.Queue()

    def read_commands() -> None:
        while True:
            try:
                commands.put(input("sensor> ").strip().lower())
            except EOFError:
                return

    threading.Thread(target=read_commands, daemon=True).start()
    print("Commands: motion, clear, fire, smokeclear, temp <C>, humidity <%>, poweroff, poweron, quit, crash")
    print("Telemetry is simulated; no physical fire/power equipment is connected.")
    temperature, humidity = 24.0, 48.0
    try:
        while True:
            temperature += random.uniform(-0.35, 0.35)
            humidity = max(20.0, min(70.0, humidity + random.uniform(-1.0, 1.0)))
            for name, value in (("temperature", round(temperature, 1)), ("humidity", round(humidity, 1))):
                publish_json(client, f"{prefix}/{name}", {"value": value, "unit": "C" if name == "temperature" else "%", "time": now_iso()}, qos=0)
            try:
                command = commands.get(timeout=args.interval)
            except queue.Empty:
                continue
            if command == "quit":
                break
            if command == "crash":
                print("Simulating an unexpected client exit", flush=True)
                os._exit(1)
            if command in {"motion", "clear"}:
                detected = command == "motion"
                publish_json(client, f"{prefix}/motion", {"detected": detected, "time": now_iso()}, qos=1)
                print(f"Motion {'detected' if detected else 'cleared'}")
            elif command in {"fire", "smokeclear"}:
                detected = command == "fire"
                publish_json(client, f"{prefix}/smoke", {"detected": detected, "smoke_ppm": 420 if detected else 0, "time": now_iso()}, qos=1, retain=True)
                print(f"Smoke detected: {detected}")
            elif command == "poweroff":
                publish_json(client, "home/power/status", event_payload("mains_power_lost", mains="off", backup_battery="on"), qos=1, retain=True)
                print("Simulated mains power loss published from backup-powered sensor")
            elif command == "poweron":
                publish_json(client, "home/power/status", event_payload("mains_power_restored", mains="on", backup_battery="on"), qos=1, retain=True)
                print("Simulated power restoration published")
            elif command.startswith(("temp ", "humidity ")):
                name, _, raw_value = command.partition(" ")
                try:
                    value = float(raw_value)
                    if not (-20 <= value <= 60 if name == "temp" else 0 <= value <= 100):
                        raise ValueError
                except ValueError:
                    print("Use temp -20..60 or humidity 0..100")
                    continue
                if name == "temp":
                    temperature, sensor, unit = value, "temperature", "C"
                else:
                    humidity, sensor, unit = value, "humidity", "%"
                publish_json(client, f"{prefix}/{sensor}", {"value": value, "unit": unit, "time": now_iso()}, qos=0)
                print(f"Published {sensor}={value} {unit}")
            elif command:
                print("Unknown command. Use motion, clear, fire, smokeclear, temp <C>, humidity <%>, poweroff, poweron, quit, crash")
    except KeyboardInterrupt:
        pass
    finally:
        publish_json(client, "home/status/sensor-simulator/availability", {"status": "offline", "time": now_iso()}, qos=1, retain=True).wait_for_publish(timeout=5)
        client.loop_stop()
        client.disconnect()


if __name__ == "__main__":
    main()
