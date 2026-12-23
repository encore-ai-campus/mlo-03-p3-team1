"""Collect production HTTP samples and stop on server errors, throttling, or transport failures."""

import csv
import os
import time
from pathlib import Path

import gevent
from locust import events

RESULTS = Path(os.environ["SEARCH_PROD_RESULT_DIR"])
environment = None
samples = None
writer = None
tripped = False


@events.init.add_listener
def initialize(**kwargs):
    global environment
    environment = kwargs["environment"]


@events.test_start.add_listener
def start(**kwargs):
    global samples, writer, tripped
    tripped = False
    samples = (RESULTS / "http_samples.csv").open("w", encoding="utf-8", newline="", buffering=1)
    writer = csv.writer(samples)
    writer.writerow(["start_epoch", "duration_ms", "name", "http_status", "failure", "stage"])


@events.request.add_listener
def check(name, start_time, response_time, response=None, exception=None, **kwargs):
    global tripped
    if writer is None:
        return
    status = getattr(response, "status_code", 0) or 0
    shape = environment.shape_class
    users = shape.users[shape.stage]
    failure = type(exception).__name__ if exception is not None else ""
    writer.writerow([start_time or time.time() - response_time / 1000, response_time, name, status, failure, users])
    if not tripped and (status == 0 or status in (408, 429) or status >= 500):
        tripped = True
        reason = f"Immediate stop at {users} VU: HTTP {status} ({failure or 'no exception'})"
        (RESULTS / "stop_reason.txt").write_text(reason, encoding="utf-8")
        print(reason, flush=True)
        gevent.spawn(environment.runner.quit)


@events.test_stop.add_listener
def close(**kwargs):
    global writer
    if samples is not None:
        writer = None
        samples.close()
