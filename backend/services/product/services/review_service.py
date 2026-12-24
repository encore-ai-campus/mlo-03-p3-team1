# 회원의 리뷰와 문의 작성입니다.
from common.member.service import member_session

from ..repositories import review_repository as repository


def review(engine, token, body):
    return member_session(engine, token, body, repository.review)


def inquiry(engine, token, body):
    return member_session(engine, token, body, repository.inquiry)
