"""Display MQTT messages and optional client-side protocol events in a terminal."""

import argparse
import logging
import time
import uuid

from .common import connect_client, make_client, now_iso, parse_payload


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--topic", default="home/#", help="MQTT topic filter")
    parser.add_argument("--qos", type=int, choices=(0, 1, 2), default=2)
    parser.add_argument("--protocol", action="store_true", help="Show Paho MQTT protocol events")
    args = parser.parse_args()
    client = make_client(f"terminal-monitor-{uuid.uuid4().hex[:8]}")
    if args.protocol:
        logging.basicConfig(level=logging.DEBUG, format="%(asctime)s %(message)s")
        client.enable_logger(logging.getLogger("mqtt.client"))

    def connected(mqtt_client, userdata, flags, reason_code, properties):
        if reason_code.is_failure:
            print(f"Connection failed: {reason_code}", flush=True)
            return
        print(f"Connected. Subscribing to {args.topic} (max QoS {args.qos})", flush=True)
        mqtt_client.subscribe(args.topic, qos=args.qos)

    def received(mqtt_client, userdata, message):
        payload = parse_payload(message.payload)
        print(f"{now_iso()} RX topic={message.topic} qos={message.qos} "
              f"retain={int(message.retain)} dup={int(message.dup)} data={payload}", flush=True)

    client.on_connect = connected
    client.on_message = received
    connect_client(client)
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        client.disconnect()
        client.loop_stop()


if __name__ == "__main__":
    main()
