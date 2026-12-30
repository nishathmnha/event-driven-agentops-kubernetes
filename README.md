# AgentOps · Asynchronous blog jobs

Submit a topic, receive a job ID, and use that ID to check the result. FastAPI publishes to RabbitMQ. The worker simulates generation for five seconds and returns a short placeholder. No LLM credentials or external calls are involved.

## Start on Windows

Open PowerShell in this folder with Docker Desktop running. Use a fresh folder. Stop any previous copy of the demo using port 8080 before starting this version. Rebuild both services together because their message contract has changed.

```powershell
py -3.12 support/tools/init_env.py
docker compose up -d --build
docker compose ps
```

The setup script creates a local RabbitMQ password in .env and keeps an existing file. Allow time for the broker to start. The API listens at http://127.0.0.1:8080. Interactive API documentation is at http://127.0.0.1:8080/docs.

## Use Postman

Import **AgentOps.postman_collection.json** into Postman Desktop. The collection includes its own baseUrl and jobId variables. No environment or API key is needed. Avoid environment variables with the same names.

| Request | What to do | Expected response |
| --- | --- | --- |
| 01 Submit a blog | Send once for each new job | 202 with job_id and status_url. The script stores jobId. |
| 02 Get job status | Send again to refresh the saved ID | 200 with status. Completed jobs include result. |
| 03 Check queue health | Check connectivity if a job stays queued | 200 with ready, retry, dead and workers. Expect at least one worker when the stack is ready. |
| 04 Inspect Prometheus metrics | Inspect the local queue and completion metrics | 200 with plain text |
| 05 Reject a short word count | Exercise validation without creating a job | 422 is expected |
| 06 Look up an unknown job | Exercise the missing-job response | 404 is expected |

For automatic polling, run the **Blog jobs** folder once in Collection Runner. It sends one POST and checks the same job every two seconds, up to 35 checks. A failed job fails the success assertion. A polling timeout leaves the job running. Sending 01 again creates a different job and replaces the saved ID. Copy the earlier status_url if you need both.

### Submit a job

```http
POST /blogs
Content-Type: application/json

{
  "topic": "Kubernetes",
  "word_count": 300
}
```

The required topic is trimmed and must contain 1–250 characters. The optional word_count is an integer from 50 to 1000 and defaults to 300. The simulation ignores the requested length. Unknown fields, including run and failure, return HTTP 422.

### Follow the returned URL

```json
{
  "job_id": "c74bc0c0d0234b759bf38918fa90bd32",
  "status": "queued",
  "status_url": "/jobs/c74bc0c0d0234b759bf38918fa90bd32"
}
```

The Location header contains the same relative path. GET /jobs/{job_id} reports the latest state. Short-lived states can pass between checks.

| Status | Meaning |
| --- | --- |
| queued | RabbitMQ accepted the request. The API is waiting for a worker update. |
| processing | A worker started an attempt. |
| retrying | A handled failure scheduled another attempt. |
| completed | The result is available. |
| failed | Three attempts failed. Read error and inspect the dead-letter queue. |

Example completed response

```json
{
  "job_id": "c74bc0c0d0234b759bf38918fa90bd32",
  "status": "completed",
  "submitted_at": "2026-12-29T12:00:00Z",
  "finished_at": "2026-12-29T12:00:05Z",
  "result": "Simulated blog about Kubernetes"
}
```

A successful GET can report a failed job. HTTP 200 means the status lookup worked. HTTP 503 on POST means the broker did not confirm publication. A blind resubmission could create a duplicate.

## Test retries locally

The worker setting affects **all** jobs it receives. Run one scenario at a time in an isolated Compose demo. Wait for earlier jobs to finish first. After each change, send the same 01 request and refresh 02. Inspect worker logs to see each attempt.

```powershell
$env:MOCK_FAILURE = "once"
docker compose up -d --no-deps --force-recreate agent-ms
docker compose logs -f agent-ms
```

Press Ctrl+C to stop following logs. With once, the worker fails attempt 1, waits about three seconds through RabbitMQ, then completes attempt 2 in about five seconds. To exercise the dead-letter queue, set the mode to always and submit a new job.

```powershell
$env:MOCK_FAILURE = "always"
docker compose up -d --no-deps --force-recreate agent-ms
```

After three failed attempts, 02 shows failed and the dead count in 03 increases. Restore normal operation before running the collection or benchmarks.

```powershell
$env:MOCK_FAILURE = "none"
docker compose up -d --no-deps --force-recreate agent-ms
```

## Scope and limits

- This local teaching project has no authentication or per-user job authorization. Keep it private. The operations endpoints are for the local lab.
- Run one FastAPI process. It holds up to 10,000 job records in memory. At capacity, a new request evicts the oldest submitted terminal job or returns 429 if all jobs are active. Restarting the API clears state and counters. Unknown or evicted jobs return 404.
- Broker delivery can repeat after a disconnect. Duplicate terminal events are ignored for known jobs. Repeated POSTs create new jobs. Persistent shared storage and idempotent processing would be important for a real deployment.
- The Helm demo uses ephemeral RabbitMQ storage. Stop Compose with `docker compose down` when finished. See [Kubernetes and load testing](support/BENCHMARK.md) for the updated k6 workflow. This README replaces the earlier batch-based walkthrough.
- See [FastAPI MS](fastapi_ms/README.md) and [Agent MS](agent_ms/README.md) for independent development and test commands.
