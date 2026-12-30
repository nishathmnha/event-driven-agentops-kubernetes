"""Collect a local benchmark from the job IDs logged by k6."""
from datetime import datetime
import json
import math
from pathlib import Path
import re
import sys
import time
from urllib.request import urlopen


def job_ids(log, expected):
    ids = re.findall(r"JOB_ID=([0-9a-f]{32})\b", log)
    if len(ids) != expected or len(set(ids)) != expected:
        raise ValueError(f"Expected exactly {expected} distinct job IDs in the k6 log")
    return ids


def summarize(label, rows):
    done = [r for r in rows if r["status"] == "completed"]
    failed = sum(r["status"] == "failed" for r in rows)
    out = dict(run=label, submitted=len(rows), completed=len(done), failed=failed,
               pending=len(rows)-len(done)-failed)
    if done and len(done) == len(rows):
        if not all(r.get("worker") for r in done):
            raise ValueError("Enable benchmarkDetails in the local Helm release before testing")
        pairs = [(datetime.fromisoformat(r["submitted_at"]), datetime.fromisoformat(r["finished_at"]))
                 for r in done]
        durations = sorted((end-start).total_seconds() for start, end in pairs)
        batch = max(end for _, end in pairs) - min(start for start, _ in pairs)
        out.update(batch_seconds=round(batch.total_seconds(), 3),
                   p95_seconds=round(durations[math.ceil(.95*len(done))-1], 3),
                   workers_used=len({r["worker"] for r in done}))
    return out


def wait(base, label, ids, timeout=330):
    deadline = time.monotonic() + timeout
    rows = {jid: {"status": "queued"} for jid in ids}
    while time.monotonic() < deadline:
        for jid, row in rows.items():
            if row["status"] in ("completed", "failed"):
                continue
            with urlopen(f"{base}/jobs/{jid}", timeout=6) as res:
                status = json.load(res)
            if status["job_id"] != jid:
                raise ValueError("Job identifier mismatch")
            rows[jid] = status
        if all(r["status"] in ("completed", "failed") for r in rows.values()):
            break
        time.sleep(2)
    return summarize(label, list(rows.values()))


if __name__ == "__main__":
    label = sys.argv[1]
    if not re.fullmatch(r"[a-zA-Z0-9_-]{1,48}", label):
        sys.exit("Invalid local benchmark label")
    path = Path("results") / (label + ".json")
    ids = job_ids(path.with_suffix(".log").read_text(encoding="utf-8"), 30)
    row = wait(sys.argv[2] if len(sys.argv) > 2 else "http://127.0.0.1:8080", label, ids)
    path.write_text(json.dumps(row, indent=2), encoding="utf-8")
    print(path, row)
    if row["completed"] != 30:
        sys.exit("Incomplete or failed trial")
