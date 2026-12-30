"""A deterministic stand-in for a slow agent. Runs entirely in the worker."""
import os
import time


def run(job):
    delay = float(os.getenv("MOCK_SECONDS", "30"))
    if not 0 <= delay <= 60:
        raise ValueError("MOCK_SECONDS must be between 0 and 60")
    time.sleep(delay)
    return "Simulated blog about " + job["topic"]
