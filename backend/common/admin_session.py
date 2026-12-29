# 관리자 로그인 세션을 확인합니다. 로그인은 사용자 서비스가 처리하고, 모든 서비스가 같은 DB의 세션을 확인합니다.
from hashlib import sha256

from sqlalchemy import text

ADMIN_COOKIE = "omni_admin_session"


def digest(token: str) -> str:
    return sha256(token.encode()).hexdigest()


def find_admin(engine, token: str):
    """로그인한 관리자의 admin_id와 name. 만료됐거나 사용 중지된 계정이면 None."""
    if not token:
        return None
    with engine.connect() as connection:
        return connection.execute(text("""
            SELECT a.admin_id, a.name FROM admin_sessions s JOIN admin_users a ON a.admin_id=s.admin_id
            WHERE s.token_hash=:token AND s.expires_at>UNIX_TIMESTAMP() AND a.is_active
        """), {"token": digest(token)}).first()
