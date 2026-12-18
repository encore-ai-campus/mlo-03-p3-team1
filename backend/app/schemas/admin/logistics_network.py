# [기능 A 소유] Level 1. 전국 물류 네트워크 요청·응답 스키마를 정의합니다.
# 데이터 분석(analytics) 모듈의 스키마를 import하지 않습니다.
from pydantic import BaseModel, ConfigDict


class CenterResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    center_id: int
    center_code: str
    center_name: str
    region: str
    address: str | None = None
    is_active: bool = True
