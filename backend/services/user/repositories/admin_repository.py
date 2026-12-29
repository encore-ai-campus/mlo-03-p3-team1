# 관리자 계정과 로그인 세션을 바꾸는 SQL입니다.
from sqlalchemy import text


def _run(connection, sql, **values):
    return connection.execute(text(sql), values)


def find_for_login(connection, email):
    # 동시에 여러 번 시도해도 실패 횟수를 정확히 세도록 로그인이 끝날 때까지 이 계정을 잠근다.
    return _run(connection, """
        SELECT admin_id, name, password_hash, is_active, failed_count, locked_until>UNIX_TIMESTAMP() AS locked
        FROM admin_users WHERE email=:email FOR UPDATE
    """, email=email).first()


def save_failure(connection, admin_id, failed_count):
    _run(connection, "UPDATE admin_users SET failed_count=:count WHERE admin_id=:id", id=admin_id, count=failed_count)


def lock(connection, admin_id, seconds):
    _run(connection, """UPDATE admin_users SET failed_count=0, locked_until=UNIX_TIMESTAMP()+:seconds
                        WHERE admin_id=:id""", id=admin_id, seconds=seconds)


def start_session(connection, admin_id, token, old, seconds):
    _run(connection, "UPDATE admin_users SET failed_count=0, locked_until=0 WHERE admin_id=:id", id=admin_id)
    # 만료 시각 범위나 없는 세션을 바로 지우면 빈 구간까지 잠겨, 동시에 로그인한 관리자끼리 교착 상태가 된다.
    # 이 관리자의 만료 세션과 이 브라우저의 이전 세션만 찾아서, 실제로 있는 행만 지운다.
    for row in _run(connection, """SELECT token_hash FROM admin_sessions WHERE token_hash=:old
                                   OR (admin_id=:id AND expires_at<=UNIX_TIMESTAMP())""", id=admin_id, old=old).all():
        end_session(connection, row.token_hash)
    _run(connection, """INSERT INTO admin_sessions(token_hash,admin_id,expires_at)
                        VALUES(:token,:id,UNIX_TIMESTAMP()+:seconds)""", id=admin_id, token=token, seconds=seconds)


def remaining_seconds(connection, token):
    return _run(connection, "SELECT expires_at-UNIX_TIMESTAMP() FROM admin_sessions WHERE token_hash=:token",
                token=token).scalar()


def end_session(connection, token):
    _run(connection, "DELETE FROM admin_sessions WHERE token_hash=:token", token=token)
