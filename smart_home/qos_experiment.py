"""Compare QoS delivery counts and sender completion time on the local broker."""

from __future__ import annotations

import argparse
import threading
import time
import uuid

from .common import connect_client, make_client


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--count", type=int, default=50, help="messages to publish per QoS level")
    args = parser.parse_args()
    run_id = uuid.uuid4().hex[:8]
    received_ids = {0: set(), 1: set(), 2: set()}
    duplicates = {0: 0, 1: 0, 2: 0}
    lock = threading.Lock()
    subscribed = threading.Event()
    client = make_client(f"qos-lab-{run_id}")

    def connected(mqtt_client, userdata, flags, reason_code, properties):
        if reason_code.is_failure:
            print(f"Broker connection failed: {reason_code}")
            return
        mqtt_client.subscribe("home/lab/qos/#", qos=2)

    def received(mqtt_client, userdata, msg):
        try:
            level = int(msg.topic.rsplit("/", 1)[-1])
            fields = dict(part.split("=", 1) for part in msg.payload.decode().split(";"))
            if fields.get("run") != run_id or level not in received_ids:
                return
            sequence = int(fields["seq"])
        except (ValueError, KeyError, UnicodeDecodeError):
            return
        with lock:
            if sequence in received_ids[level]:
                duplicates[level] += 1
            received_ids[level].add(sequence)

    def subscription_ready(mqtt_client, userdata, mid, reason_codes, properties):
        if not any(code.is_failure for code in reason_codes):
            subscribed.set()

    client.on_connect = connected
    client.on_message = received
    client.on_subscribe = subscription_ready
    connect_client(client)
    if not subscribed.wait(timeout=10):
        client.disconnect()
        client.loop_stop()
        raise RuntimeError("Subscription was not acknowledged within 10 seconds")
    print(f"Publishing {args.count} messages per QoS to local broker (run {run_id})")
    for qos in (0, 1, 2):
        topic = f"home/lab/qos/{qos}"
        start = time.perf_counter()
        infos = [client.publish(topic, f"run={run_id};seq={i}", qos=qos) for i in range(args.count)]
        if qos:
            for info in infos:
                info.wait_for_publish(timeout=15)
        elapsed = time.perf_counter() - start
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            with lock:
                if len(received_ids[qos]) >= args.count:
                    break
            time.sleep(0.05)
        with lock:
            received_count = len(received_ids[qos])
            duplicate_count = duplicates[qos]
        metric = "publish-call time" if qos == 0 else "publish/ack time"
        print(f"QoS {qos}: sent={args.count}, unique_received={received_count}, duplicates={duplicate_count}, {metric}={elapsed:.4f}s")
    print("Run repeated baseline and impaired-link trials, then compare message counts and sender timings.")
    client.loop_stop()
    client.disconnect()


if __name__ == "__main__":
    main()
