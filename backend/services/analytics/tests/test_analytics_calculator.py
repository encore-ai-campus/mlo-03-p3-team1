# [기능 B 소유] 데이터 분석 지표 산식·예측·이상 감지 단위 테스트입니다.
from datetime import date, timedelta

import pytest

from services.analytics.services import analytics_calculator as calc


def test_safe_ratio_handles_zero_denominator():
    assert calc.safe_ratio(10, 0) is None
    assert calc.safe_ratio(3100, 50, digits=2) == 62.0
    assert calc.safe_ratio(4, 210) == 0.019


def test_fill_daily_series_fills_missing_days_with_zero():
    start = date(2026, 12, 1)
    series = calc.fill_daily_series({start: 5, start + timedelta(days=2): 7}, start, start + timedelta(days=2))

    assert series == [(date(2026, 12, 1), 5.0), (date(2026, 12, 2), 0.0), (date(2026, 12, 3), 7.0)]


def test_moving_average_forecast_uses_recent_window():
    history = [100] * 10 + [200] * 7

    assert calc.moving_average_forecast(history, horizon=3) == [200.0, 200.0, 200.0]
    assert calc.moving_average_forecast([], horizon=2) == [0.0, 0.0]
    assert calc.moving_average_forecast([10, 20], horizon=0) == []


def test_detect_throughput_spikes_finds_spike_and_drop():
    start = date(2026, 12, 1)
    values = [100, 102, 98, 101, 99, 100, 103, 400, 100, 101, 99, 100, 102, 98, 100, 0]
    series = [(start + timedelta(days=i), float(v)) for i, v in enumerate(values)]

    found = calc.detect_throughput_spikes(series)

    assert [(item["anomaly_type"], item["detected_on"]) for item in found] == [
        ("THROUGHPUT_SPIKE", date(2026, 12, 8)),
        ("THROUGHPUT_DROP", date(2026, 12, 16)),
    ]
    assert found[0]["severity"] == "CRITICAL"


def test_detect_throughput_spikes_ignores_flat_series():
    start = date(2026, 12, 1)
    series = [(start + timedelta(days=i), 100.0) for i in range(10)]

    assert calc.detect_throughput_spikes(series) == []


@pytest.mark.parametrize(
    ("total", "delayed", "expected"),
    [(9, 9, None), (100, 19, None), (100, 20, "WARNING"), (100, 40, "CRITICAL")],
)
def test_classify_delay(total, delayed, expected):
    assert calc.classify_delay(total, delayed) == expected


@pytest.mark.parametrize(("count", "expected"), [(0, None), (1, "WARNING"), (5, "CRITICAL")])
def test_classify_stockout(count, expected):
    assert calc.classify_stockout(count) == expected
