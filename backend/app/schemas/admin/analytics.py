# [기능 B 소유] Level 4. 데이터 분석 요청·응답 스키마를 정의합니다.
# 물류 네트워크(logistics_network) 모듈의 스키마를 import하지 않습니다. 센터는 center_id 값으로만 참조합니다.
from datetime import date

from pydantic import BaseModel


class MetricItem(BaseModel):
    key: str
    label: str
    value: float
    unit: str | None = None


class AnalyticsOverviewResponse(BaseModel):
    start_date: date
    end_date: date
    center_id: int | None = None
    metrics: list[MetricItem]
