"""Single-process demo API. Job state is local and bounded."""
from collections import Counter, OrderedDict
from contextlib import asynccontextmanager
from datetime import datetime, timezone
import json
import os
import threading
import time
from typing import Literal
from uuid import uuid4

import pika
from fastapi import FastAPI, HTTPException, Response
from prometheus_client import CollectorRegistry, Gauge, generate_latest, CONTENT_TYPE_LATEST
from pydantic import BaseModel, ConfigDict, Field

import broker

lock = threading.Lock()
jobs = OrderedDict()
totals = Counter()
last_duration = 0.0
MAX_JOBS = 10000
FINAL = {"completed", "failed"}
ORDER = {"processing": 1, "retrying": 2, "completed": 3, "failed": 3}


class Blog(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    topic: str = Field(min_length=1, max_length=250, examples=["Kubernetes"])
    word_count: int = Field(default=300, ge=50, le=1000, strict=True)


class Accepted(BaseModel):
    job_id: str
    status: Literal["queued"]
    status_url: str


class JobStatus(BaseModel):
    job_id: str
    status: Literal["queued", "processing", "retrying", "completed", "failed"]
    submitted_at: datetime
    finished_at: datetime | None = None
    result: str | None = None
    error: str | None = None
    worker: str | None = None


def record(row):
    """Ignore duplicate, late and out-of-order events, even across retries."""
    global last_duration
    if not isinstance(row, dict):
        raise ValueError("Expected a job event")
    jid, state, attempt = row["job_id"], row["status"], row["attempt"]
    rank = (int(attempt), ORDER[state])
    with lock:
        job = jobs.get(jid)
        if job is None or job["status"] in FINAL or rank <= job["rank"]:
            return
        if state in FINAL:
            finished = float(row["finished"])
            if state == "completed":
                result = row["result"]
                if not isinstance(result, str):
                    raise ValueError("Invalid result")
                job["result"] = result
                last_duration = finished - job["submitted"]
            else:
                job["error"] = "Blog generation failed after retries."
            job.update(finished=finished, worker=row.get("worker"))
            totals[state] += 1
        job.update(status=state, rank=rank)


def collect(stop):
    while not stop.is_set():
        try:
            with broker.channel() as ch:
                ch.basic_qos(prefetch_count=20)
                for method, _, body in ch.consume(broker.RECEIPTS, auto_ack=False,
                                                  inactivity_timeout=1):
                    if stop.is_set():
                        break
                    if method:
                        try:
                            record(json.loads(body))
                        except (ValueError, KeyError, TypeError):
                            ch.basic_nack(delivery_tag=method.delivery_tag, requeue=False)
                            continue
                        ch.basic_ack(delivery_tag=method.delivery_tag)
        except (pika.exceptions.AMQPError, OSError) as exc:
            print("Receipt connection:", type(exc).__name__, flush=True)
            stop.wait(2)


@asynccontextmanager
async def lifespan(app):
    stop = threading.Event()
    thread = threading.Thread(target=collect, args=(stop,), daemon=True)
    thread.start()
    yield
    stop.set()
    thread.join(3)


app = FastAPI(title="AgentOps Blog Jobs", version="2.0", lifespan=lifespan)


@app.get("/health", tags=["Operations"])
def health():
    try:
        return broker.depths()
    except Exception as exc:
        raise HTTPException(503, "Check RabbitMQ") from exc


@app.post("/blogs", status_code=202, response_model=Accepted, tags=["Blogs"])
def submit(blog: Blog, response: Response):
    """Queue one blog. Poll the URL in Location for its latest status."""
    jid = uuid4().hex
    message = dict(**blog.model_dump(), job_id=jid, submitted=time.time())
    with lock:
        if len(jobs) >= MAX_JOBS:
            old = next((k for k, v in jobs.items() if v["status"] in FINAL), None)
            if old is None:
                raise HTTPException(429, "All job slots are busy", headers={"Retry-After": "5"})
            del jobs[old]
        jobs[jid] = dict(submitted=message["submitted"], status="queued", rank=(0, 0))
    try:
        broker.publish(message)
    except Exception as exc:
        with lock:
            if jobs.get(jid, {}).get("status") == "queued":
                jobs.pop(jid, None)
        raise HTTPException(503, {"job_id": jid, "reason": "Publication unconfirmed"}) from exc
    url = f"/jobs/{jid}"
    response.headers.update({"Location": url, "Retry-After": "2", "Cache-Control": "no-store"})
    return {"job_id": jid, "status": "queued", "status_url": url}


@app.get("/jobs/{job_id}", response_model=JobStatus, response_model_exclude_none=True,
         tags=["Blogs"])
def get_job(job_id: str, response: Response):
    """Return the latest known state. A completed job includes simulated text."""
    with lock:
        if job_id not in jobs:
            raise HTTPException(404, "Unknown or expired job")
        job = jobs[job_id].copy()
    response.headers["Cache-Control"] = "no-store"
    out = dict(job_id=job_id, status=job["status"],
               submitted_at=datetime.fromtimestamp(job["submitted"], timezone.utc))
    if job["status"] in FINAL:
        out["finished_at"] = datetime.fromtimestamp(job["finished"], timezone.utc)
        out.update(result=job.get("result"), error=job.get("error"))
        if os.getenv("BENCHMARK_DETAILS") == "1":
            out["worker"] = job.get("worker")
    else:
        response.headers["Retry-After"] = "2"
    return out


@app.get("/metrics", tags=["Operations"], response_class=Response)
def metrics():
    reg = CollectorRegistry()
    d = health()
    for key, metric in (("ready", "queue_depth"), ("retry", "retry_depth"),
                        ("dead", "dead_depth"), ("workers", "workers")):
        Gauge("blog_" + metric, key, registry=reg).set(d[key])
    with lock:
        for k in ("completed", "failed"):
            Gauge("blog_" + k + "_total", "Unique receipts since launch", registry=reg).set(totals[k])
        Gauge("blog_last_duration_seconds", "Latest success", registry=reg).set(last_duration)
    return Response(generate_latest(reg), headers={"Content-Type": CONTENT_TYPE_LATEST})
