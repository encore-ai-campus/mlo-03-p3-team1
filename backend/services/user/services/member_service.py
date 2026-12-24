from secrets import token_urlsafe

from argon2.exceptions import VerifyMismatchError

from common.core.exceptions import InvalidRequestException
from common.member.repository import Members
from common.member.service import Unauthorized, digest, member_session, member_transaction, reflect_elapsed_stages

from ..repositories import member_repository as repository
from .auth_service import hasher


def verify(row, password):
    try:
        if row:
            return hasher.verify(row.password_hash, password.get_secret_value())
        hasher.hash(password.get_secret_value())
    except VerifyMismatchError:
        pass
    raise Unauthorized("이메일 또는 비밀번호를 확인해 주세요.")


def login(engine, old, body):
    with engine.begin() as connection:
        member = Members(connection)
        row = repository.find(member, str(body.email).lower())
        verify(row, body.password)
        token = token_urlsafe(32)
        repository.start(member, row.user_id, digest(token), digest(old))
        reflect_elapsed_stages(member)
        return token, member.read()


def current(engine, token):
    return member_session(engine, token)


def logout(engine, token):
    with member_transaction(engine) as member:
        repository.end(member, digest(token))


def withdraw(engine, token, body):
    def delete_account(member, data):
        verify(repository.current_credentials(member), data.password)
        repository.withdraw(member)

    return member_session(engine, token, body, delete_account, check_revision=False, result=lambda member: None)


def preferences(engine, token, body):
    return member_session(engine, token, body, repository.preferences,
                          result=lambda member: {"revision": body.revision + 1})


def profile(engine, token, body):
    return member_session(engine, token, body, repository.profile)


def change_password(engine, token, body):
    def replace_password(member, data):
        verify(repository.current_credentials(member), data.current)
        value = data.new_password.get_secret_value()
        if not value.strip() or value == data.current.get_secret_value():
            raise InvalidRequestException("기존과 다른 비밀번호를 입력해 주세요.")
        repository.change_password(member, hasher.hash(value))

    return member_session(engine, token, body, replace_password, result=lambda member: None)
