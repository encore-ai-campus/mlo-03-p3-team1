# 회원 요청이 함께 쓰는 로그인 세션 처리입니다.
from contextlib import contextmanager
from hashlib import sha256

from sqlalchemy.exc import IntegrityError

from .. import order_progress
from ..core.config import get_settings
from ..core.exceptions import AppException, ConflictException
from .repository import Members


class Unauthorized(AppException):
    status_code = 401
    code = "UNAUTHORIZED"


def digest(token):
    return sha256(token.encode()).hexdigest()


@contextmanager
def member_transaction(engine):
    """한 트랜잭션에서 회원 요청을 처리하고, DB 무결성 오류는 409로 바꾼다."""
    try:
        with engine.begin() as connection:
            yield Members(connection)
    except IntegrityError:
        raise ConflictException("중복 요청 또는 변경된 상품입니다. 새로고침해 주세요.") from None


def reflect_elapsed_stages(member):
    """시간이 지나 바뀔 주문 단계를 저장한다. 어느 화면에서나 같은 단계가 보이도록 회원의 주문을 읽기 전에 호출한다."""
    order_progress.progress_by_elapsed_time(member.db, get_settings().order_stage_interval_seconds, member.uid)


def member_session(engine, token, body=None, operation=None, *, check_revision=True, result=None):
    """로그인한 회원의 요청을 한 트랜잭션에서 처리한다. operation은 (회원, body)를 받아 DB를 바꾸고,
    result는 회원을 받아 응답을 만든다. result가 없으면 최신 회원 상태를 돌려준다.
    로그인하지 않았으면 조회(body 없음)는 None, 변경은 401이다."""
    with member_transaction(engine) as member:
        if not member.identify(digest(token)):
            if body is None:
                return None
            raise Unauthorized("다시 로그인해 주세요.")
        reflect_elapsed_stages(member)
        if operation:
            if check_revision:
                member.advance(body)
            operation(member, body)
        return result(member) if result else member.read()
