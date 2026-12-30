"""Send new jobs, read receipts and inspect RabbitMQ queue depth."""
import os
import json
from contextlib import contextmanager
import pika

RECEIPTS = "blog.receipts"
JOBS, RETRY, DEAD = "blog.jobs", "blog.retry", "blog.dead"


@contextmanager
def channel():
    conn = pika.BlockingConnection(pika.ConnectionParameters(
        host=os.getenv("MQ_HOST", "rabbitmq"), port=int(os.getenv("MQ_PORT", "5672")),
        virtual_host="agentops",
        credentials=pika.PlainCredentials(os.environ["MQ_USER"], os.environ["MQ_PASS"]),
        socket_timeout=3, stack_timeout=8, heartbeat=180, blocked_connection_timeout=10))
    try:
        ch = conn.channel()
        ch.exchange_declare(exchange="blog.dlx", exchange_type="direct", durable=True)
        ch.queue_declare(queue=DEAD, durable=True)
        ch.queue_bind(queue=DEAD, exchange="blog.dlx", routing_key=DEAD)
        ch.queue_declare(queue=JOBS, durable=True, arguments={
            "x-dead-letter-exchange": "blog.dlx", "x-dead-letter-routing-key": DEAD})
        ch.queue_declare(queue=RETRY, durable=True, arguments={
            "x-message-ttl": 3000, "x-dead-letter-exchange": "",
            "x-dead-letter-routing-key": JOBS})
        ch.queue_declare(queue=RECEIPTS, durable=True,
                         arguments={"x-message-ttl": 3600000})
        ch.confirm_delivery()
        yield ch
    finally:
        if conn.is_open:
            conn.close()


def send(ch, job):
    ch.basic_publish(exchange="", routing_key=JOBS, mandatory=True,
                     body=json.dumps(job).encode(),
                     properties=pika.BasicProperties(
                         content_type="application/json", delivery_mode=2,
                         message_id=job["job_id"], headers={"attempt":1}))


def publish(job):
    with channel() as ch:
        send(ch, job)


def depths():
    with channel() as ch:
        counts = [ch.queue_declare(queue=q, passive=True).method
                  for q in (JOBS, RETRY, DEAD)]
        return dict(ready=counts[0].message_count, retry=counts[1].message_count,
                    dead=counts[2].message_count, workers=counts[0].consumer_count)
