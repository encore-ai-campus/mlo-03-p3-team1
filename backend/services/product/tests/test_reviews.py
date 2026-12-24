from unittest.mock import MagicMock

import pytest
from pydantic import ValidationError

from common.core.exceptions import ConflictException
from common.member.repository import Members
from services.product.repositories import review_repository
from services.product.schemas.user import Inquiry, Review


def test_review_edit_targets_the_members_order_item_only():
    db = MagicMock()
    repo = Members(db)
    repo.uid = 5
    review = Review(user_id=5, revision=1, order=13, id=7, stars=4, body="수정한 후기", edit=True)
    review_repository.review(repo, review)
    db.execute.assert_called_once()
    sql, params = db.execute.call_args.args
    assert "UPDATE reviews SET stars=:stars, body=:body" in str(sql)
    assert "WHERE user_id=:uid AND order_id=:oid AND product_id=:pid" in str(sql)
    assert params == {"uid": 5, "oid": 13, "pid": 7, "stars": 4, "body": "수정한 후기"}


def test_missing_review_edit_does_not_recreate_review():
    db = MagicMock()
    db.execute.return_value.rowcount = 0
    repo = Members(db)
    repo.uid = 5
    with pytest.raises(ConflictException):
        review_repository.review(repo, Review(user_id=5, revision=1, order=13, id=7, stars=4, body="수정", edit=True))
    db.execute.assert_called_once()


@pytest.mark.parametrize("change", [{"remove": True}, {"body": "  "}, {"stars": 0}, {"stars": 6}])
def test_reject_invalid_review_edits(change):
    payload = dict(user_id=5, revision=1, order=13, id=7, stars=4, body="수정", edit=True)
    with pytest.raises(ValidationError):
        Review.model_validate({**payload, **change})


def test_inquiry_public_choice_only_applies_to_product_questions():
    db = MagicMock()
    repo = Members(db)
    repo.uid = 1
    calls = []
    repo.run = lambda sql, **params: calls.append((sql, params))
    base = dict(user_id=1, revision=0, title="질문", body="내용")
    review_repository.inquiry(repo, Inquiry(**base, category="성분", product=5, public=True))
    review_repository.inquiry(repo, Inquiry(**base, category="배송", product=None, public=True))
    review_repository.inquiry(repo, Inquiry(**base, category="성분", product=5))
    assert "is_public" in calls[0][0]
    # 상품 Q&A만 공개를 고를 수 있고, 기본값과 1:1 문의는 비공개다.
    assert [params["public"] for _, params in calls] == [True, False, False]
