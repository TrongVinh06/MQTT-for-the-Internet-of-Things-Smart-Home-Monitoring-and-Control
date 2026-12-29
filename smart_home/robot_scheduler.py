"""Start and stop the simulated vacuum robot at a daily local time."""

from __future__ import annotations

import os
import time
from datetime import datetime, timedelta

from .common import connect_client, make_client, now_iso, publish_json


def main() -> None:
    start_text = os.getenv("ROBOT_START_TIME", "20:00")
    duration = max(1, int(os.getenv("ROBOT_DURATION_MINUTES", "10")))
    hour, minute = (int(part) for part in start_text.split(":"))
    client = make_client("robot-scheduler", "home/status/robot-scheduler/availability")
    connect_client(client)
    publish_json(client, "home/status/robot-scheduler/availability", {"status": "online", "time": now_iso()}, retain=True)
    print(f"Robot schedule: daily at {hour:02d}:{minute:02d} for {duration} minutes. Ctrl+C to stop.")
    last_started = None
    stopping_at = None
    try:
        while True:
            now = datetime.now().astimezone()
            if now.hour == hour and now.minute == minute and last_started != now.date():
                publish_json(client, "home/devices/robot/command", {"action": "start", "source": "schedule", "time": now_iso()}, qos=1)
                last_started = now.date()
                stopping_at = now + timedelta(minutes=duration)
                print("Scheduled robot start published")
            if stopping_at and now >= stopping_at:
                publish_json(client, "home/devices/robot/command", {"action": "stop", "source": "schedule", "time": now_iso()}, qos=1)
                stopping_at = None
                print("Scheduled robot stop published")
            time.sleep(10)
    except KeyboardInterrupt:
        pass
    finally:
        client.loop_stop()
        client.disconnect()


if __name__ == "__main__":
    main()
