"""Compare successful trials from local k6 job summaries. Standard library only."""
import json
from pathlib import Path
from statistics import median
import sys


def load_group(folder, label):
    rows = []
    for f in sorted(folder.glob(label + "-*.json")):
        row = json.loads(f.read_text(encoding="utf-8-sig"))
        if row.get("run") != f.stem:
            raise ValueError(f"{f}: filename must match run ID")
        if tuple(row.get(k) for k in ("submitted", "completed", "failed", "pending")) != (30, 30, 0, 0):
            raise ValueError(f"{f}: needs 30 submissions, 30 completions, no failures or pending work")
        if label == "fixed" and row["workers_used"] != 1:
            raise ValueError(f"{f}: expected exactly one worker in the baseline")
        if min(row["batch_seconds"], row["p95_seconds"]) <= 0:
            raise ValueError(f"{f}: bad timing")
        rows.append(row)
    if not rows:
        raise ValueError(f"No {label}-*.json in {folder}")
    return rows


def compare(folder):
    a, b = (load_group(folder, k) for k in ("fixed", "scaled"))
    if len(a) != len(b):
        raise ValueError("Use the same number of successful trials on each side")
    if len(a) < 3:
        print("Preliminary comparison. Aim for at least three runs per configuration.")
    times = []
    for label, rows in (("Fixed", a), ("Scaled", b)):
        batch = median(r["batch_seconds"] for r in rows)
        p95 = median(r["p95_seconds"] for r in rows)
        times.append(batch)
        print(f"{label}: n={len(rows)}, median batch={batch:.3f}s, "
              f"median of run p95s={p95:.3f}s, jobs/s at median time={30/batch:.3f}")
    if all(r["workers_used"] == 1 for r in b):
        print("Check KEDA scaling events: only one worker completed jobs in every scaled run.")
    print(f"Speedup={times[0]/times[1]:.2f}x, batch time reduction={(1-times[1]/times[0])*100:.1f}%")


if __name__ == "__main__":
    try:
        compare(Path(sys.argv[1] if len(sys.argv) > 1 else "results"))
    except (KeyError, ValueError, TypeError, OSError) as exc:
        sys.exit(f"Cannot compare: {exc}")
