"""사용자 수를 단계별로 늘리고 단계마다 결과를 따로 집계한다. 여러 부하테스트가 함께 쓴다.

locust -f search/locustfile.py,common/step_load.py 처럼 시나리오 파일 뒤에 붙여 실행한다.
Locust 기본 통계는 모든 단계를 합치므로, 단계별 비교에는 이 파일이 만드는 표와 CSV를 쓴다.
요청을 이 프로세스에서 직접 세므로 분산 실행(--master/--worker)은 지원하지 않는다.
"""
import csv
import math
import time
from collections import defaultdict
from datetime import datetime
from pathlib import Path

from locust import LoadTestShape, events

RESULTS = Path(__file__).resolve().parents[1] / "results"
FIELDS = ("users", "name", "requests", "failures", "fail_pct", "rps", "avg_ms", "p50_ms", "p95_ms", "p99_ms", "max_ms")


@events.init_command_line_parser.add_listener
def add_options(parser):
    group = parser.add_argument_group("단계별 부하")
    group.add_argument("--stage-users", default="1,5,10,20,30", help="단계별 동시 사용자 수")
    group.add_argument("--stage-seconds", type=int, default=120, help="단계당 시간(초)")
    group.add_argument("--warmup-seconds", type=int, default=30, help="단계마다 집계에서 뺄 앞부분(초)")
    group.add_argument("--stop-fail-pct", type=float, default=5, help="단계 실패율이 이 값을 넘으면 중단")
    group.add_argument("--stop-p95-ms", type=float, default=10000, help="단계 p95가 이 값을 넘으면 중단")


def percentile(ordered, ratio):
    return ordered[max(0, math.ceil(len(ordered) * ratio) - 1)]


def summarize(users, name, samples, seconds):
    times = sorted(elapsed for elapsed, _ in samples)
    failures = sum(failed for _, failed in samples)
    return {
        "users": users, "name": name, "requests": len(times), "failures": failures,
        "fail_pct": round(100 * failures / len(times), 2), "rps": round(len(times) / seconds, 2),
        "avg_ms": round(sum(times) / len(times)), "p50_ms": round(percentile(times, 0.5)),
        "p95_ms": round(percentile(times, 0.95)), "p99_ms": round(percentile(times, 0.99)),
        "max_ms": round(times[-1]),
    }


class StepLoad(LoadTestShape):
    def __init__(self):
        super().__init__()
        self.stage = 0
        self.stage_started = None
        self.samples = defaultdict(list)
        self.rows = []
        events.request.add_listener(self.on_request)
        events.test_stop.add_listener(self.on_stop)

    def reset_time(self):
        # Locust가 첫 tick() 직전에 부른다. test_start 이벤트는 첫 tick()보다 늦어서 쓸 수 없다.
        super().reset_time()
        self.options = self.runner.environment.parsed_options
        self.users = [int(value) for value in self.options.stage_users.split(",")]
        if min(self.users) < 1:
            raise ValueError("--stage-users는 1 이상이어야 합니다.")
        if not 0 <= self.options.warmup_seconds < self.options.stage_seconds:
            raise ValueError("--warmup-seconds는 0 이상, --stage-seconds 미만이어야 합니다.")
        self.stage, self.stage_started, self.rows = 0, None, []
        self.samples.clear()

    def on_request(self, name, response_time, exception, **_):
        if self.stage_started is None:
            return
        elapsed = time.monotonic() - self.stage_started
        if self.options.warmup_seconds <= elapsed < self.options.stage_seconds:
            self.samples[name].append((response_time, exception is not None))

    def finish_stage(self):
        """끝난 단계를 집계하고, 다음 단계로 가도 되는지 돌려준다."""
        users, seconds = self.users[self.stage], self.options.stage_seconds - self.options.warmup_seconds
        samples = {name: values for name, values in self.samples.items() if values}
        self.samples.clear()
        if not samples:
            print(f"[{users}명] 집계 구간에 끝난 요청이 없어 중단합니다.")
            return False
        total = summarize(users, "전체", [s for values in samples.values() for s in values], seconds)
        self.rows += [total, *(summarize(users, name, samples[name], seconds) for name in sorted(samples))]
        print(f"[{users}명] {total['rps']} RPS, p50 {total['p50_ms']}ms, p95 {total['p95_ms']}ms, 실패 {total['fail_pct']}%")
        if total["fail_pct"] > self.options.stop_fail_pct or total["p95_ms"] > self.options.stop_p95_ms:
            print("중단 기준을 넘어 다음 단계는 실행하지 않습니다.")
            return False
        return True

    def tick(self):
        if self.stage_started is None:
            self.stage_started = time.monotonic()
        elif time.monotonic() - self.stage_started >= self.options.stage_seconds:
            if not self.finish_stage() or self.stage + 1 >= len(self.users):
                return None
            self.stage += 1
            self.stage_started = time.monotonic()
        users = self.users[self.stage]
        return users, users  # 새 사용자는 1초 안에 모두 시작한다.

    def on_stop(self, environment, **_):
        if not self.rows:
            return
        scenario = Path(environment.parsed_options.locustfile.split(",")[0]).resolve().parent.name
        RESULTS.mkdir(exist_ok=True)
        path = RESULTS / f"{scenario}_{datetime.now():%Y%m%d_%H%M%S}.csv"
        with path.open("w", encoding="utf-8-sig", newline="") as file:
            writer = csv.DictWriter(file, FIELDS)
            writer.writeheader()
            writer.writerows(self.rows)
        print(f"단계별 결과: {path}")
