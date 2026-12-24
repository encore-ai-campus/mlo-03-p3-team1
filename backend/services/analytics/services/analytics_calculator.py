# [기능 B 소유] 데이터 분석 지표 산식, 수요 예측, 이상 감지 계산을 정의합니다.
# DB에 의존하지 않는 순수 함수로 두어 단위 테스트로 검증합니다.
import math
from collections.abc import Sequence
from datetime import date, timedelta

# 이상 감지 기준값 (팀 합의 후 조정)
SPIKE_WINDOW_DAYS = 7  # 처리량 급변 판단에 쓰는 직전 기간
SPIKE_WARNING_Z = 2.5
SPIKE_CRITICAL_Z = 3.5
DELAY_MIN_SHIPMENTS = 10  # 이 건수 미만이면 지연율 판단에서 제외
DELAY_WARNING_RATE = 0.2
DELAY_CRITICAL_RATE = 0.4
STOCKOUT_CRITICAL_COUNT = 5
FORECAST_WINDOW_DAYS = 7  # 이동평균 예측에 쓰는 최근 기간


def safe_ratio(numerator: float, denominator: float, scale: float = 1.0, digits: int = 4) -> float | None:
    """분모가 0이면 None. 화면에서는 '—'로 표시한다."""
    if not denominator:
        return None
    return round(float(numerator) * scale / float(denominator), digits)


def date_range(start: date, end: date) -> list[date]:
    return [start + timedelta(days=offset) for offset in range((end - start).days + 1)]


def fill_daily_series(values: dict[date, float], start: date, end: date) -> list[tuple[date, float]]:
    """빠진 일자를 0으로 채운 일별 시계열을 만든다."""
    return [(day, float(values.get(day, 0))) for day in date_range(start, end)]


def moving_average_forecast(
    history: Sequence[float], horizon: int, window: int = FORECAST_WINDOW_DAYS
) -> list[float]:
    """최근 window일 평균을 horizon일 동안 예측값으로 사용한다. (MVP 기준 모델)"""
    if horizon <= 0:
        return []
    recent = list(history)[-window:]
    if not recent:
        return [0.0] * horizon
    average = round(sum(recent) / len(recent), 2)
    return [average] * horizon


def z_score(value: float, baseline: Sequence[float]) -> tuple[float, float] | None:
    """(z 점수, 기준 평균). 기준 데이터가 부족하거나 변동이 없으면 None."""
    if len(baseline) < 2:
        return None
    mean = sum(baseline) / len(baseline)
    variance = sum((item - mean) ** 2 for item in baseline) / (len(baseline) - 1)
    std = math.sqrt(variance)
    if std == 0:
        return None
    return (value - mean) / std, mean


def detect_throughput_spikes(
    series: Sequence[tuple[date, float]],
    window: int = SPIKE_WINDOW_DAYS,
) -> list[dict]:
    """각 일자의 값을 직전 window일과 비교해 급증·급감을 찾는다."""
    found = []
    for index in range(window, len(series)):
        day, value = series[index]
        baseline = [item for _, item in series[index - window:index]]
        result = z_score(value, baseline)
        if result is None:
            continue
        score, mean = result
        if abs(score) < SPIKE_WARNING_Z:
            continue
        found.append(
            {
                "anomaly_type": "THROUGHPUT_SPIKE" if score > 0 else "THROUGHPUT_DROP",
                "severity": "CRITICAL" if abs(score) >= SPIKE_CRITICAL_Z else "WARNING",
                "detected_on": day,
                "metric_value": value,
                "baseline": round(mean, 2),
            }
        )
    return found


def classify_delay(total_shipments: int, delayed_shipments: int) -> str | None:
    if total_shipments < DELAY_MIN_SHIPMENTS:
        return None
    rate = delayed_shipments / total_shipments
    if rate >= DELAY_CRITICAL_RATE:
        return "CRITICAL"
    if rate >= DELAY_WARNING_RATE:
        return "WARNING"
    return None


def classify_stockout(stockout_count: int) -> str | None:
    if stockout_count >= STOCKOUT_CRITICAL_COUNT:
        return "CRITICAL"
    if stockout_count > 0:
        return "WARNING"
    return None
