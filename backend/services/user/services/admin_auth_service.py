from secrets import token_urlsafe

from common.admin_session import digest, find_admin
from common.core.config import admin_session_seconds
from common.core.permissions import AdminUnauthorized
from common.member.service import Unauthorized

from ..repositories import admin_repository as repository
from .member_service import verify

MAX_FAILURES = 5
LOCK_SECONDS = 15 * 60
# 계정이 없거나 잠겼거나 사용 중지됐을 때도 같은 문구를 써서, 어떤 이메일이 관리자인지 드러내지 않는다.
LOGIN_FAILED = "이메일 또는 비밀번호를 확인해 주세요. 5번 틀리면 15분 동안 로그인할 수 없습니다."


def _matches(row, password):
    try:
        verify(row, password)  # 계정이 없어도 해시를 계산해 응답 시간 차이를 줄인다.
        return True
    except Unauthorized:
        return False


def _data(admin, seconds):
    # admin_id는 화면이 다시 로그인한 사람이 같은 관리자인지, expires_in은 언제 화면을 가릴지 판단하는 데 쓴다.
    return {"admin_id": admin.admin_id, "name": admin.name, "expires_in": seconds}


def session(engine, token):
    admin = find_admin(engine, token)
    if admin:
        with engine.connect() as connection:
            seconds = repository.remaining_seconds(connection, digest(token))
        if seconds and seconds > 0:  # 두 조회 사이에 로그아웃했거나 만료됐을 수 있다.
            return _data(admin, seconds)
    raise AdminUnauthorized("관리자 로그인이 필요합니다.")


def login(engine, old, body):
    seconds = admin_session_seconds()
    with engine.begin() as connection:
        row = repository.find_for_login(connection, str(body.email).lower())
        matched = _matches(row, body.password)
        if row and row.is_active and not row.locked:
            if matched:
                token = token_urlsafe(32)
                repository.start_session(connection, row.admin_id, digest(token), digest(old),
                                         seconds)
                return token, _data(row, seconds)
            if row.failed_count + 1 >= MAX_FAILURES:
                repository.lock(connection, row.admin_id, LOCK_SECONDS)
            else:
                repository.save_failure(connection, row.admin_id, row.failed_count + 1)
    # 트랜잭션 안에서 예외를 내면 실패 횟수까지 취소되므로, 저장이 끝난 뒤에 거절한다.
    raise AdminUnauthorized(LOGIN_FAILED)


def logout(engine, token):
    with engine.begin() as connection:
        repository.end_session(connection, digest(token))
