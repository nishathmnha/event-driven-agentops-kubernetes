# RabbitMQ message contract · v2

Use the agentops virtual host and matching service versions. All times are Unix seconds in broker events. HTTP timestamps are UTC. The API publishes a persistent message to blog.jobs with header attempt set to 1.

```json
{"job_id":"demo01","topic":"Kubernetes","word_count":300,"submitted":1700000000.0}
```

Agent MS publishes processing and retrying updates and a terminal completed or failed event to blog.receipts. Every update carries job_id, worker, attempt and status. Terminal events carry finished. Only successful events include result.

```json
{"job_id":"demo01","worker":"agent-1","attempt":1,"status":"completed","finished":1700000005.1,"result":"Simulated blog about Kubernetes"}
```

On a handled failure in attempts 1 or 2, the worker publishes the original body to blog.retry with an incremented attempt header. RabbitMQ routes it back to blog.jobs after about three seconds. On the third failure the worker publishes failed and rejects the job without requeue so it goes to blog.dead. Receipts expire in the queue after one hour. The API ignores unknown IDs, stale progress and duplicate terminal events. Publishing, acknowledging and recording are separate operations. Delivery can repeat.
