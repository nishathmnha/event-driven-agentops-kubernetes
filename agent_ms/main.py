"""Stateless work consumer. Outputs are synthetic."""
import json
import os
from pathlib import Path
import signal
import socket
import threading
import time
import pika
import broker
from agent import run

stop = threading.Event()
worker = os.getenv("WORKER_ID", socket.gethostname())
marker = Path(os.getenv("WORKER_MARKER", "/tmp/connected"))


def process(ch, method, props, body):
    tag = method.delivery_tag
    try:
        job = json.loads(body)
        attempt = int((props.headers or {}).get("attempt", 1))
        jid = job["job_id"]
        if not 1 <= attempt <= 3:
            raise ValueError("Invalid attempt")
    except (TypeError, ValueError, KeyError):
        ch.basic_nack(delivery_tag=tag, requeue=False)
        return

    def notify(status, **fields):
        event = dict(job_id=jid, worker=worker, status=status, attempt=attempt, **fields)
        broker.send(ch, event, receipt=True)

    print("running", jid, "attempt", attempt, flush=True)
    notify("processing")
    try:
        mode = os.getenv("MOCK_FAILURE", "none")
        if mode == "always" or (mode == "once" and attempt == 1):
            raise RuntimeError("Controlled worker failure")
        result = run(job)
    except Exception as exc:
        print("attempt failed", jid, attempt, type(exc).__name__, flush=True)
        if attempt < 3:
            broker.send(ch, job, attempt + 1)
            notify("retrying")
            ch.basic_ack(delivery_tag=tag)
        else:
            notify("failed", finished=time.time())
            ch.basic_nack(delivery_tag=tag, requeue=False)
        return
    notify("completed", result=result, finished=time.time())
    ch.basic_ack(delivery_tag=tag)
    print("completed", jid, "attempt", attempt, flush=True)


def main():
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: stop.set())
    while not stop.is_set():
        try:
            with broker.channel() as ch:
                ch.basic_qos(prefetch_count=1)
                for method, props, body in ch.consume(broker.JOBS, auto_ack=False,
                                                      inactivity_timeout=1):
                    if stop.is_set():
                        break
                    marker.touch()
                    if method:
                        process(ch, method, props, body)
        except (pika.exceptions.AMQPError, OSError) as exc:
            print("Reconnecting:",type(exc).__name__,flush=True)
        finally:
            marker.unlink(missing_ok=True)
        stop.wait(2)


if __name__ == "__main__":
    main()
