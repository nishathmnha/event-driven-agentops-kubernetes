import json
from unittest.mock import Mock
import pytest
from fastapi.testclient import TestClient
import main as api
import broker


@pytest.fixture
def lab(monkeypatch):
    api.jobs.clear()
    api.totals.clear()
    monkeypatch.delenv("BENCHMARK_DETAILS", raising=False)
    sent = []
    monkeypatch.setattr(broker, "publish", sent.append)
    monkeypatch.setattr(broker, "depths", lambda: dict(ready=len(sent), retry=0, dead=0, workers=0))
    return TestClient(api.app), sent


def test_submit_and_count_one_receipt(lab, monkeypatch):
    client, sent = lab
    response = client.post("/blogs", json={"topic": " Kubernetes "})
    assert response.status_code == 202
    job, = sent
    jid = job["job_id"]
    url = "/jobs/" + jid
    assert response.json() == dict(job_id=jid, status="queued", status_url=url)
    assert response.headers["Location"] == url
    assert set(job) == {"topic", "word_count", "job_id", "submitted"}
    assert job["word_count"] == 300 and job["topic"] == "Kubernetes"
    assert client.get(url).json()["status"] == "queued"
    assert client.get("/health").json()["ready"] == 1
    for attempt, status in [(1, "processing"), (1, "retrying"), (2, "processing")]:
        api.record(dict(job_id=jid, attempt=attempt, status=status))
        assert client.get(url).json()["status"] == status
    api.record(dict(job_id=jid, attempt=1, status="retrying"))
    assert client.get(url).json()["status"] == "processing"
    row = dict(job_id=jid, finished=job["submitted"]+5, worker="agent-1",
               status="completed", attempt=2, result="Simulated blog")
    api.record(row)
    api.record(row)
    api.record(dict(row, status="failed"))
    data = client.get(url).json()
    assert data["status"] == "completed" and data["result"] == "Simulated blog"
    assert "error" not in data and "worker" not in data
    monkeypatch.setenv("BENCHMARK_DETAILS", "1")
    assert client.get(url).json()["worker"] == "agent-1"
    assert "blog_completed_total 1.0" in client.get("/metrics").text


def test_independent_jobs(lab):
    client, sent = lab
    a, b = [client.post("/blogs", json={"topic": "Demo"}).json() for _ in range(2)]
    assert a["job_id"] != b["job_id"]
    api.record(dict(job_id=a["job_id"], status="failed", attempt=3, finished=sent[0]["submitted"]+6))
    failed = client.get(a["status_url"]).json()
    assert failed["status"] == "failed" and failed["error"] and "result" not in failed
    assert client.get(b["status_url"]).json()["status"] == "queued"
    assert "blog_failed_total 1.0" in client.get("/metrics").text


def test_publish_contract():
    ch = Mock()
    job = {"job_id": "demo", "topic": "test"}
    broker.send(ch, job)
    args = ch.basic_publish.call_args.kwargs
    assert args["routing_key"] == "blog.jobs"
    assert args["properties"].headers == {"attempt": 1}
    assert json.loads(args["body"]) == job


@pytest.mark.parametrize("body", [{}, {"topic": "  "}, {"topic": "x"*251},
    {"topic": "x", "word_count": 49}, {"topic": "x", "word_count": 1001},
    {"topic": "x", "failure": "once"}, {"topic": "x", "run": "batch"}])
def test_invalid(lab, body):
    client, sent = lab
    assert client.get("/jobs/missing").status_code == 404
    assert client.post("/blogs", json=body).status_code == 422
    assert not sent


def test_confirmation_failure(lab, monkeypatch):
    client, _ = lab
    monkeypatch.setattr(broker, "publish", Mock(side_effect=OSError))
    res = client.post("/blogs", json={"topic": "test"})
    assert res.status_code == 503 and res.json()["detail"]["job_id"]
    assert not api.jobs


def test_capacity(lab, monkeypatch):
    client, sent = lab
    monkeypatch.setattr(api, "MAX_JOBS", 1)
    first = client.post("/blogs", json={"topic": "test"}).json()
    assert client.post("/blogs", json={"topic": "next"}).status_code == 429
    api.record(dict(job_id=first["job_id"], status="failed", attempt=3, finished=sent[0]["submitted"]+6))
    assert client.post("/blogs", json={"topic": "next"}).status_code == 202
    assert client.get(first["status_url"]).status_code == 404
