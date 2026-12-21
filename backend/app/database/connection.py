# PyMySQL과 SQLAlchemy create_engine으로 MariaDB 엔진과 커넥션 풀을 관리합니다.
from functools import lru_cache

from sqlalchemy import Engine, create_engine
from sqlalchemy.engine import URL

from ..core.config import get_settings


@lru_cache
def get_engine() -> Engine:
    # 엔진은 처음 요청될 때 한 번만 만든다. 앱 import만으로는 DB에 접속하지 않는다.
    settings = get_settings()
    url = URL.create(
        drivername="mysql+pymysql",
        username=settings.db_user,
        password=settings.db_password,
        host=settings.db_host,
        port=settings.db_port,
        database=settings.db_name,
        query={"charset": "utf8mb4"},
    )
    return create_engine(url, hide_parameters=True, pool_pre_ping=True, pool_recycle=3600)
