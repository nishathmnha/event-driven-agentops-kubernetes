import pytest
from support.tools.wait_run import job_ids, summarize


def test_k6_ids():
    ids = ["a"*32, "b"*32]
    assert job_ids("\n".join('level=info msg="JOB_ID='+i+'"' for i in ids), 2) == ids
    with pytest.raises(ValueError):
        job_ids(("JOB_ID="+ids[0]+"\n") * 2, 2)


def test_benchmark_summary():
    rows = [dict(status="completed", submitted_at="2026-01-01T00:00:00Z",
                 finished_at=f"2026-01-01T00:00:{n:02}Z", worker=str(n % 2))
            for n in range(1, 21)]
    summary = summarize("test", rows)
    assert summary["batch_seconds"] == 20 and summary["p95_seconds"] == 19
    assert summary["workers_used"] == 2
    rows[0]["status"] = "failed"
    rows[1]["status"] = "retrying"
    summary = summarize("test", rows)
    assert summary["failed"] == 1 and summary["pending"] == 1 and "p95_seconds" not in summary
