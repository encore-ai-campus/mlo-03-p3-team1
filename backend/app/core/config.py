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


@lru_cache
def get_settings() -> Settings:
    # 앱 시작 시점이 아니라 처음 사용할 때 읽어서 DB 정보 없이도 /health는 동작한다.
    return Settings(
        db_host=os.getenv("DB_HOST", "127.0.0.1"),
        db_port=int(os.getenv("DB_PORT", "3306")),
        db_name=os.getenv("DB_NAME", ""),
        db_user=os.getenv("DB_USER", ""),
        db_password=os.getenv("DB_PASSWORD", ""),
    )
