"""Smart-home automation controller."""

from __future__ import annotations

import threading
import time

from .common import connect_client, env_float, event_payload, make_client, now_iso, parse_payload, publish_json


class HomeController:
    def __init__(self) -> None:
        self.client = make_client("home-controller", "home/status/controller/availability")
        self.lock = threading.RLock()
        self.temp: float | None = None
        self.humidity: float | None = None
        self.ac_mode = "OFF"
        self.humidifier_on = False
        self.smoke_rooms: set[str] = set()
        self.anti_theft = False
        self.light_timer: threading.Timer | None = None
        self.low_temp = env_float("COMFORT_TEMP_LOW", 22.0)
        self.high_temp = env_float("COMFORT_TEMP_HIGH", 26.0)
        self.humidity_on = env_float("HUMIDITY_ON_BELOW", 38.0)
        self.humidity_off = env_float("HUMIDITY_OFF_AT", 45.0)
        self.light_timeout = 8

    def start(self) -> None:
        self.client.on_connect = self.on_connect
        self.client.on_message = self.on_message
        connect_client(self.client)
        publish_json(self.client, "home/status/controller/availability", {"status": "online", "time": now_iso()}, retain=True)
        print("Home controller is running. Press Ctrl+C to stop.")
        print(f"Comfort band: {self.low_temp:g}–{self.high_temp:g} °C; humidifier on below {self.humidity_on:g}% and off at {self.humidity_off:g}%")
        try:
            while True:
                publish_json(self.client, "home/status/controller/heartbeat", {"time": now_iso()}, qos=0)
                time.sleep(10)
        except KeyboardInterrupt:
            pass
        finally:
            if self.light_timer:
                self.light_timer.cancel()
            self.client.loop_stop()
            self.client.disconnect()

    def on_connect(self, client, userdata, flags, reason_code, properties) -> None:
        if reason_code.is_failure:
            print(f"Broker connection failed: {reason_code}")
            return
        client.subscribe([
            ("home/+/sensors/temperature", 0),
            ("home/+/sensors/humidity", 0),
            ("home/+/sensors/motion", 1),
            ("home/+/sensors/smoke", 1),
            ("home/power/status", 1),
            ("home/mode/anti-theft/set", 1),
            ("home/mode/anti-theft/state", 1),
        ])

    def on_message(self, client, userdata, msg) -> None:
        data = parse_payload(msg.payload)
        topic = msg.topic
        if topic.endswith("/temperature"):
            with self.lock:
                self.temp = float(data.get("value", 24))
                self.apply_ac()
        elif topic.endswith("/humidity"):
            with self.lock:
                self.humidity = float(data.get("value", 45))
                self.apply_humidifier()
        elif topic.endswith("/motion"):
            self.on_motion(bool(data.get("detected", False)))
        elif topic.endswith("/smoke") and isinstance(data.get("detected"), bool):
            with self.lock:
                was_active = bool(self.smoke_rooms)
                if data["detected"]:
                    self.smoke_rooms.add(topic)
                else:
                    self.smoke_rooms.discard(topic)
                is_active = bool(self.smoke_rooms)
                if is_active != was_active or msg.retain:
                    self.command("sprinkler", {"on": is_active, "reason": "smoke detected" if is_active else "all smoke sensors clear", **event_payload("sprinkler_activation" if is_active else "sprinkler_stop")}, qos=2, retain=True)
                if data["detected"] and not was_active:
                    self.on_fire(data)
        elif topic == "home/power/status":
            self.on_power(data, retained=msg.retain)
        elif topic == "home/mode/anti-theft/set":
            self.set_anti_theft(bool(data.get("armed", False)))
        elif topic == "home/mode/anti-theft/state":
            self.anti_theft = bool(data.get("armed", False))

    def apply_ac(self) -> None:
        if self.temp is None:
            return
        new_mode = self.ac_mode
        if self.temp <= self.low_temp:
            new_mode = "HEAT"
        elif self.temp >= self.high_temp:
            new_mode = "COOL"
        elif self.ac_mode == "HEAT" and self.temp >= self.low_temp + 0.5:
            new_mode = "OFF"
        elif self.ac_mode == "COOL" and self.temp <= self.high_temp - 0.5:
            new_mode = "OFF"
        if new_mode != self.ac_mode:
            self.ac_mode = new_mode
            self.command("ac", {"mode": new_mode, "reason": f"room temperature {self.temp:.1f} °C"}, qos=1)

    def apply_humidifier(self) -> None:
        if self.humidity is None:
            return
        new_state = self.humidifier_on
        if self.humidity < self.humidity_on:
            new_state = True
        elif self.humidity >= self.humidity_off:
            new_state = False
        if new_state != self.humidifier_on:
            self.humidifier_on = new_state
            self.command("humidifier", {"on": new_state, "reason": f"humidity {self.humidity:.1f}%"})

    def on_motion(self, detected: bool) -> None:
        if detected:
            self.command("light", {"on": True, "reason": "motion detected"})
            if self.light_timer:
                self.light_timer.cancel()
            self.light_timer = threading.Timer(self.light_timeout, self.turn_light_off)
            self.light_timer.daemon = True
            self.light_timer.start()
            if self.anti_theft:
                self.command("siren", {"on": True, "reason": "intrusion while anti-theft armed"})
                self.alert("intrusion", "Phát hiện chuyển động khi chế độ chống trộm đang bật")
        else:
            self.turn_light_off()

    def turn_light_off(self) -> None:
        self.command("light", {"on": False, "reason": "motion timeout/cleared"})

    def on_fire(self, data: dict) -> None:
        details = {key: value for key, value in data.items() if key not in {"event", "event_id", "time", "message"}}
        self.alert("fire", "Smoke/fire sensor triggered; simulated sprinkler activated", source_event_id=data.get("event_id"), **details)
        self.command("siren", {"on": True, "reason": "fire alarm"})

    def on_power(self, data: dict, retained: bool = False) -> None:
        event = data.get("event")
        if event == "mains_power_lost" or data.get("mains") == "off":
            if not retained:
                self.alert("power_loss", "Mains power lost; alert sent by the simulated backup-powered sensor", source_event_id=data.get("event_id"), mains=data.get("mains"))
        elif event == "mains_power_restored" or data.get("mains") == "on":
            if not retained:
                self.alert("power_restored", "Mains power restored", source_event_id=data.get("event_id"), mains=data.get("mains"))

    def set_anti_theft(self, armed: bool) -> None:
        self.anti_theft = armed
        publish_json(self.client, "home/mode/anti-theft/state", {"armed": armed, "time": now_iso()}, qos=1, retain=True)
        print(f"Anti-theft {'ARMED' if armed else 'DISARMED'}")

    def command(self, device: str, payload: dict, qos: int = 1, retain: bool = False) -> None:
        publish_json(self.client, f"home/devices/{device}/command", {"time": now_iso(), **payload}, qos=qos, retain=retain)

    def alert(self, alert_type: str, message: str, **details) -> None:
        payload = event_payload(alert_type, message=message, **details)
        publish_json(self.client, f"home/alerts/{alert_type}", payload, qos=1, retain=False)
        print(f"[ALERT] {alert_type}: {message}")


def main() -> None:
    HomeController().start()


if __name__ == "__main__":
    main()
