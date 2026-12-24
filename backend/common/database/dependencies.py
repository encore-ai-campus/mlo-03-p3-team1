# DB 연결이 필요한 곳에 SQLAlchemy Engine을 주입합니다.
# 트랜잭션은 서비스에서 engine.begin()으로 열고, 같은 연결을 Repository에 전달합니다.
from sqlalchemy import Engine

from .connection import get_engine


def get_db_engine() -> Engine:
    # 테스트에서는 app.dependency_overrides로 이 함수를 교체한다.
    return get_engine()
