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
    # 관리자 로그인으로 전환하는 동안만 함께 허용하는 토큰이다. 비어 있으면 로그인만 허용한다.
    admin_api_token: str
    kafka_bootstrap_servers: str


def _integer(name: str, default: int) -> int:
    try:
        return int(os.getenv(name) or default)
    except ValueError:
        raise ValueError(f"{name}에는 정수를 넣어야 합니다.") from None


def admin_session_seconds() -> int:
    """관리자 로그인 유지 시간(초). 사용 중이어도 연장하지 않는다."""
    # 이 값이 잘못돼도 관리자 로그인만 실패하고 DB를 쓰는 다른 기능은 동작하도록 Settings에 넣지 않는다.
    seconds = _integer("ADMIN_SESSION_SECONDS", 3600)
    if not 60 <= seconds <= 86400:
        raise ValueError("ADMIN_SESSION_SECONDS는 60 이상 86400 이하여야 합니다.")
    return seconds


@lru_cache
def get_settings() -> Settings:
    # 앱 시작 시점이 아니라 처음 사용할 때 읽어서 DB 정보 없이도 /health는 동작한다.
    return Settings(
        db_host=os.getenv("DB_HOST", "127.0.0.1"),
        db_port=_integer("DB_PORT", 3306),
        db_name=os.getenv("DB_NAME", ""),
        db_user=os.getenv("DB_USER", ""),
        db_password=os.getenv("DB_PASSWORD", ""),
        order_stage_interval_seconds=max(0, _integer("ORDER_STAGE_INTERVAL_SECONDS", 1800)),
        admin_api_token=os.getenv("ADMIN_API_TOKEN", ""),
        kafka_bootstrap_servers=os.getenv("KAFKA_BOOTSTRAP_SERVERS", "").strip(),
    )
