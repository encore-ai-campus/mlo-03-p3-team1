from hashlib import sha256
from secrets import token_urlsafe

from argon2.exceptions import VerifyMismatchError
from sqlalchemy.exc import IntegrityError

from common.core.config import get_settings
from common.core.exceptions import AppException, ConflictException, InvalidRequestException
from ...repositories import order_repository
from ...repositories.member_repository import Members
from ...schemas.user.member import Preferences
from .auth_service import hasher


class Unauthorized(AppException):
    status_code = 401
    code = "UNAUTHORIZED"


def digest(token):
    return sha256(token.encode()).hexdigest()


def verify(row, password):
    try:
        if row:
            return hasher.verify(row.password_hash, password.get_secret_value())
        hasher.hash(password.get_secret_value())
    except VerifyMismatchError:
        pass
    raise Unauthorized("이메일 또는 비밀번호를 확인해 주세요.")


def login(engine, old, data):
    with engine.begin() as connection:
        repo = Members(connection)
        row = repo.find(str(data.email).lower())
        verify(row, data.password)
        token = token_urlsafe(32)
        repo.start(row.user_id, digest(token), digest(old))
        return token, repo.read()


def search_orders(engine, token, criteria):
    with engine.begin() as connection:
        repo = Members(connection)
        if not repo.identify(digest(token)):
            raise Unauthorized("다시 로그인해 주세요.")
        return repo.search_order_ids(criteria)


def session(engine, token, body=None, operation=None):
    try:
        with engine.begin() as connection:
            repo = Members(connection)
            if operation == "logout":
                repo.end(digest(token))
                return None
            if not repo.identify(digest(token)):
                if body is None:
                    return None
                raise Unauthorized("다시 로그인해 주세요.")
            # 조회·클레임·리뷰가 같은 단계를 보도록 회원 요청마다 시간 경과분을 먼저 반영한다.
            order_repository.progress_by_elapsed_time(
                connection, get_settings().order_stage_interval_seconds, repo.uid)
            if operation == "withdraw":
                row = repo.current_credentials()
                verify(row, body.password)
                repo.withdraw()
                return None
            if operation:
                repo.advance(body)
                if operation == "password":
                    verify(repo.current_credentials(), body.current)
                    value = body.new_password.get_secret_value()
                    if not value.strip() or value == body.current.get_secret_value():
                        raise InvalidRequestException("기존과 다른 비밀번호를 입력해 주세요.")
                    repo.change_password(hasher.hash(value))
                    return None
                operation(repo, body)
                if isinstance(body, Preferences):
                    return {"revision": body.revision + 1}
            return repo.read()
    except IntegrityError:
        raise ConflictException("중복 요청 또는 변경된 상품입니다. 새로고침해 주세요.") from None
