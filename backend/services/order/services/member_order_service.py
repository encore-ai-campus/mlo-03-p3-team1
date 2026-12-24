# 회원의 결제, 취소·반품·교환 신청, 주문 검색입니다.
from common.member.repository import Members
from common.member.service import Unauthorized, digest, member_session, reflect_elapsed_stages

from ..repositories import checkout_repository as repository


def checkout(engine, token, body):
    return member_session(engine, token, body, repository.checkout)


def claim(engine, token, body):
    return member_session(engine, token, body, repository.claim)


def search_orders(engine, token, criteria):
    with engine.begin() as connection:
        member = Members(connection)
        if not member.identify(digest(token)):
            raise Unauthorized("다시 로그인해 주세요.")
        reflect_elapsed_stages(member)
        return repository.search_order_ids(member, criteria)
