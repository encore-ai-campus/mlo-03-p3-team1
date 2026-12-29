from collections import Counter
from datetime import datetime

import pytest

from scripts.generate_reviews import MEMBERS, _body, kind_of, reviews_for, volume_of
from scripts.review_seed_copy import BADS, CATEGORY_KIND, GOODS, OVERRIDES


def product(number, category=103, name="온빛 수분 크림 50ml"):
    return {"product_id": number, "category_id": category, "product_name": name}


def test_twenty_distinct_reviews_per_product():
    for number, category in enumerate(CATEGORY_KIND, 1):
        rows = reviews_for(product(number, category))
        assert len(rows) == 20
        assert len({r["body"] for r in rows}) == 20
        assert len({r["member"] for r in rows}) == 20
        for row in rows:
            assert 0 < len(row["body"]) <= 500
            assert 0 <= row["member"] < MEMBERS
            assert datetime(2025, 12, 1) < row["ordered_at"] < row["created_at"] < datetime(2026, 12, 29)


def test_same_product_gives_same_reviews():
    assert reviews_for(product(7)) == reviews_for(product(7))
    assert reviews_for(product(7)) != reviews_for(product(8))


def test_star_distribution():
    stars = Counter(r["stars"] for n in range(1000) for r in reviews_for(product(n)))
    assert stars[5] / 20000 == pytest.approx(0.85, abs=0.01)
    assert stars[4] / 20000 == pytest.approx(0.10, abs=0.01)
    assert (stars[1] + stars[2] + stars[3]) / 20000 == pytest.approx(0.05, abs=0.01)


@pytest.mark.parametrize("category,name,kind", [
    (1004, "위칙 손소독 휴대용 포켓 스프레이 20ml 2개입 세트", "sanitizer"),
    (1004, "카밀 핸드크림 미니 기획 5종", "hand"),
    (605, "피카소 하트 손거울", "tool"),
    (605, "유기농 본 화장솜 원형 60개입", "disposable"),
    (1005, "닥터원더 악어발팩 3+1기획", "footpeel"),
    (502, "세잔느 내추럴 매트 쉐이딩", "powder"),
    (103, "이즈앤트리 겔크림 50ml 더블기획 (+실리콘 랩핑 패치)", "cream"),
    (101, "썸바이미 미라클 토너 350ml 기획세트", "toner"),
    (604, "모로칸오일 세라믹 브러시 35mm", "hairtool"),
    (603, "비비또 실리콘 빅 클렌징 브러쉬", "tool"),
    (601, "필리밀리 포인트 블러셔브러시 885", "brush"),
    (1005, "말표 신발탈취제 풀잎향 120ml", "any"),
    (701, "프라나롬 티트리 오일 10ml", "any"),
    (602, "메리쏘드 쁘띠착 내추럴 속눈썹", "lash"),
    (602, "카이 AUGER 눈썹수정칼 3개입", "tool"),
    (404, "셀퓨전씨 쿨링 썬 패치 4회분", "patch"),
])
def test_kind_follows_product_name(category, name, kind):
    assert kind_of(category, name) == kind


def test_every_kind_has_copy():
    assert set(CATEGORY_KIND.values()) | {kind for _, _, kind in OVERRIDES} <= set(GOODS)


def test_one_topic_appears_once_in_a_review():
    from random import Random
    for kind in GOODS:
        for stars in (1, 3, 4, 5):
            for seed in range(60):
                body = _body(Random(seed), stars, kind, None)
                topics = Counter(topic for topic, text in GOODS[kind] + BADS[kind] if text in body)
                assert not topics or max(topics.values()) == 1, body


def test_four_stars_never_say_no_effect():
    from random import Random
    no_effect = [text for kind in BADS for topic, text in BADS[kind] if topic == "체감"]
    for kind in GOODS:
        for seed in range(60):
            assert not any(text in _body(Random(seed), 4, kind, None) for text in no_effect)


def test_volume_only_when_unambiguous():
    assert volume_of("크림 50ml") == "50ml"
    assert volume_of("크림 50ml 기획 (+5ml)") is None
    assert volume_of("틴트 6colors") is None
