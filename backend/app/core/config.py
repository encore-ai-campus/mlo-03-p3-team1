# .env에서 환경변수를 읽고 설정값을 검증합니다.
import os
from dataclasses import dataclass
from functools import lru_cache


@dataclass(frozen=True)
class Settings:
    db_host: str
    db_port: int
    db_name: str
    db_user: str
    db_password: str
    # 주문 접수 후 이 간격(초)마다 주문 단계를 한 단계씩 자동 진행한다. 0이면 자동 진행하지 않는다.
    order_stage_interval_seconds: int
    # 관리자 인증 구현 전 임시 보호용 토큰이다. 비어 있으면 관리자 주문 API를 거부한다.
    admin_api_token: str
    kafka_bootstrap_servers: str


@lru_cache
def get_settings() -> Settings:
    # 앱 시작 시점이 아니라 처음 사용할 때 읽어서 DB 정보 없이도 /health는 동작한다.
    return Settings(
        db_host=os.getenv("DB_HOST", "127.0.0.1"),
        db_port=int(os.getenv("DB_PORT", "3306")),
        db_name=os.getenv("DB_NAME", ""),
        db_user=os.getenv("DB_USER", ""),
        db_password=os.getenv("DB_PASSWORD", ""),
        order_stage_interval_seconds=max(0, int(os.getenv("ORDER_STAGE_INTERVAL_SECONDS", "1800"))),
        admin_api_token=os.getenv("ADMIN_API_TOKEN", ""),
        kafka_bootstrap_servers=os.getenv("KAFKA_BOOTSTRAP_SERVERS", "").strip(),
    )
