from common.member.repository import Members
from common.member.service import Unauthorized, digest

from ..repositories import delivery_repository


def recent_addresses(engine, token):
    with engine.begin() as connection:
        member = Members(connection)
        if not member.identify(digest(token)):
            raise Unauthorized("다시 로그인해 주세요.")
        return delivery_repository.recent_addresses(member)
