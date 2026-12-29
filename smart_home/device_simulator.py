"""Simulated actuators: light, two-way HVAC, humidifier, siren, sprinkler, vacuum robot."""

from __future__ import annotations

import time

from .common import connect_client, make_client, now_iso, parse_payload, publish_json


class DeviceSimulator:
    def __init__(self) -> None:
        self.client = make_client("device-simulator", "home/status/device-simulator/availability")
        self.states = {
            "light": {"on": False},
            "ac": {"mode": "OFF"},
            "humidifier": {"on": False},
            "siren": {"on": False},
            "sprinkler": {"on": False},
            "robot": {"state": "docked"},
        }

    def start(self) -> None:
        self.client.on_connect = self.on_connect
        self.client.on_message = self.on_message
        connect_client(self.client)
        publish_json(self.client, "home/status/device-simulator/availability", {"status": "online", "time": now_iso()}, retain=True)
        for device, state in self.states.items():
            self.report_state(device, state)
        print("Device simulator is running. Press Ctrl+C to stop.")
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            pass
        finally:
            self.client.loop_stop()
            self.client.disconnect()

    def on_connect(self, client, userdata, flags, reason_code, properties) -> None:
        if reason_code.is_failure:
            print(f"Broker connection failed: {reason_code}")
            return
        for device in self.states:
            qos = 2 if device == "sprinkler" else 1
            client.subscribe(f"home/devices/{device}/command", qos=qos)

    def on_message(self, client, userdata, msg) -> None:
        device = msg.topic.split("/")[-2]
        if device not in self.states:
            return
        command = parse_payload(msg.payload)
        state = dict(self.states[device])
        if device == "ac":
            mode = str(command.get("mode", "OFF")).upper()
            if mode not in {"HEAT", "COOL", "OFF"}:
                print(f"Ignoring invalid AC mode: {mode}")
                return
            state["mode"] = mode
        elif device == "robot":
            action = str(command.get("action", "stop")).lower()
            state["state"] = "cleaning" if action == "start" else "docked"
        else:
            state["on"] = bool(command.get("on", False))
        state.update({"time": now_iso(), "last_command_id": command.get("event_id") or command.get("command_id")})
        self.states[device] = state
        print(f"{device.upper()} -> {state}")
        self.report_state(device, state)

    def report_state(self, device: str, state: dict) -> None:
        publish_json(self.client, f"home/devices/{device}/state", state, qos=1, retain=True)


def main() -> None:
    DeviceSimulator().start()


if __name__ == "__main__":
    main()
