# FastAPI MS

Receives POST /blogs, publishes jobs to RabbitMQ and returns HTTP 202 with a job ID. GET /jobs/{job_id} reports status and returns the simulated result on completion. GET /health and GET /metrics show queue and worker activity. Use one API process because job records live in memory.

This folder is a complete project. Open it by itself in your editor. Run these commands inside this folder.

## Build the image

```powershell
docker build -t fastapi-ms:local .
```

## Test locally

The tests use a simulated RabbitMQ connection and need only Python 3.12 and the dependencies listed here.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q tests
```

## Run independently

Use a RabbitMQ broker with the agentops virtual host, queue permissions, and environment variables MQ_USER and MQ_PASS. Set MQ_HOST to the broker address and MQ_PORT to the AMQP port. Defaults are rabbitmq and 5672. Keep credentials out of source control. With the environment configured, run the following command.

```powershell
.\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8080
```

For the complete demo, use the parent folder's Compose file and README. Compose supplies the broker settings for you. The parent folder is optional when using your own broker.

## Messages

See [CONTRACT.md](CONTRACT.md) for the JSON exchanged over RabbitMQ.
