"""Consume jobs and publish retries or receipts to RabbitMQ."""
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


def send(ch, job, attempt=1, receipt=False):
    destination = RECEIPTS if receipt else RETRY
    ch.basic_publish(exchange="", routing_key=destination, mandatory=True,
                     body=json.dumps(job).encode(),
                     properties=pika.BasicProperties(
                         content_type="application/json", delivery_mode=2,
                         message_id=job["job_id"], headers={"attempt":attempt}))


