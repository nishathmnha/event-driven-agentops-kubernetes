import json
from types import SimpleNamespace
from unittest.mock import Mock
import pytest
import main


@pytest.fixture(autouse=True)
def setup_worker(monkeypatch):
    monkeypatch.setenv("MOCK_SECONDS", "0")
    monkeypatch.delenv("MOCK_FAILURE", raising=False)


def deliver(attempt=1, **fields):
    ch = Mock()
    job = dict(job_id="demo", topic="Kubernetes", word_count=300, submitted=1, **fields)
    main.process(ch, SimpleNamespace(delivery_tag=8, redelivered=False),
                 SimpleNamespace(headers={"attempt": attempt}), json.dumps(job).encode())
    messages = [call.kwargs for call in ch.basic_publish.call_args_list]
    events = [json.loads(m["body"]) for m in messages if m["routing_key"] == "blog.receipts"]
    return ch, messages, events


def test_completed():
    ch, _, events = deliver()
    assert [e["status"] for e in events] == ["processing", "completed"]
    assert events[-1]["result"] == "Simulated blog about Kubernetes"
    assert [x[0] for x in ch.method_calls] == ["basic_publish", "basic_publish", "basic_ack"]


def test_ignores_client_control():
    _, _, events = deliver(failure="always")
    assert events[-1]["status"] == "completed"


def test_retry(monkeypatch):
    monkeypatch.setenv("MOCK_FAILURE", "once")
    ch, msgs, events = deliver()
    assert msgs[1]["routing_key"] == "blog.retry"
    assert msgs[1]["properties"].headers["attempt"] == 2
    assert events[-1]["status"] == "retrying"
    ch.basic_ack.assert_called_once_with(delivery_tag=8)
    _, _, events = deliver(2)
    assert events[-1]["status"] == "completed"


def test_dead_letter(monkeypatch):
    monkeypatch.setenv("MOCK_FAILURE", "always")
    for attempt in (1, 2):
        _, msgs, events = deliver(attempt)
        assert msgs[1]["properties"].headers["attempt"] == attempt+1
        assert events[-1]["status"] == "retrying"
    ch, msgs, events = deliver(3)
    assert len(msgs) == 2 and events[-1]["status"] == "failed"
    assert "result" not in events[-1]
    ch.basic_nack.assert_called_once_with(delivery_tag=8, requeue=False)


def test_publish_failure_does_not_ack(monkeypatch):
    ch = Mock()
    ch.basic_publish.side_effect = OSError("channel lost")
    with pytest.raises(OSError):
        main.process(ch, SimpleNamespace(delivery_tag=8), SimpleNamespace(headers={}),
                     b'{"job_id":"test"}')
    ch.basic_ack.assert_not_called()
    ch.basic_nack.assert_not_called()
