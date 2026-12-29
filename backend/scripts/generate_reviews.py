"""리뷰가 없는 상품에 넣을 가상 리뷰를 만든다. DB에 접속하지 않으며, 같은 상품은 언제나 같은 리뷰가 나온다."""
import re
from datetime import datetime, timedelta
from random import Random

from .review_seed_copy import BADS, CATEGORY_KIND, CLOSERS, EXTRAS, GOODS, OPENERS, OVERRIDES

PER_PRODUCT = 20
MEMBERS = 5000
LAST_DAY = datetime(2026, 12, 28)  # 이날까지 1년 안의 날짜를 쓴다.
STARS = ((5, 85), (4, 10), (3, 3), (2, 1), (1, 1))
MAX_BODY = 500
_LINKED = ("다만 ", "근데 ", "그런데 ")


def kind_of(category_id, name):
    # [리뷰이벤트] 같은 머리말과 (+증정품)은 상품의 종류가 아니므로 빼고 본다.
    plain = re.sub(r"\[[^\]]*\]|\([^)]*\)", " ", name)
    for categories, pattern, kind in OVERRIDES:
        if category_id in categories and re.search(pattern, plain):
            return kind
    return CATEGORY_KIND.get(category_id, "tool")


def volume_of(name):
    """용량이 하나뿐일 때만 돌려준다. 기획 구성처럼 여러 개면 어느 것인지 알 수 없다."""
    found = set(re.findall(r"\d+(?:\.\d+)?(?:ml|g|매)(?![a-zA-Z가-힣])", name, re.IGNORECASE))
    return found.pop() if len(found) == 1 else None


def _pick(rng, lines, count, used):
    picked = []
    for topic, text in rng.sample(lines, len(lines)):
        if len(picked) == count:
            break
        if topic not in used:
            used.add(topic)
            picked.append(text)
    return picked


def _body(rng, stars, kind, volume):
    used = set()
    good, bad = GOODS[kind], BADS[kind]
    if stars == 5:
        opener, closer = "good", "good"
        points = _pick(rng, good, rng.choices((1, 2, 3, 4), (25, 40, 25, 10))[0], used)
        if rng.random() < 0.18:
            points += _pick(rng, EXTRAS, 1, used)
        if volume and rng.random() < 0.06 and "용량" not in used:
            points.append(f"{volume} {'구성으로' if volume.endswith('매') else '용량으로'} 샀어요")
    elif stars == 4:
        opener, closer = "good", "fine"
        points = _pick(rng, good, rng.choice((1, 2, 2, 3)), used)
        if rng.random() < 0.7:
            points += [rng.choice(_LINKED) + text for text in _pick(
                rng, [line for line in bad if line[0] != "체감"], 1, used)]  # 효과를 못 느꼈다면 4점이 아니다.
    elif stars == 3:
        opener, closer = "mid", "mid"
        points = _pick(rng, good, 1, used) + [rng.choice(_LINKED) + text for text in _pick(rng, bad, 1, used)]
    else:
        opener, closer = "bad", "bad"
        points = _pick(rng, bad, rng.choice((1, 2, 2)), used)
    closers = [s for s in CLOSERS[closer] if "쟁임" not in used or "쟁여" not in s]
    sentences = [s for s in (rng.choice(OPENERS[opener]), *points, rng.choice(closers)) if s]
    # 문장 부호와 줄바꿈 습관은 사람마다 다르다.
    end = rng.choices((".", "", "!", "~"), (45, 30, 15, 10) if stars > 3 else (70, 30, 0, 0))[0]
    if end:
        gap = rng.choices((" ", "\n"), (85, 15))[0]
    else:
        gap = rng.choices(("\n", ". "), (35, 65))[0]
    text = (end + gap).join(sentences) + end
    if stars > 3:
        text += rng.choices(("", " ㅎㅎ", " ^^", " 👍", " 😊", "!!"), (78, 7, 4, 5, 4, 2))[0] if end in ("", ".") else ""
    return text


def reviews_for(product, count=PER_PRODUCT):
    """product는 product_id, category_id, product_name을 가진 dict다."""
    rng = Random(f"bulk-review:{product['product_id']}")
    kind, volume = kind_of(product["category_id"], product["product_name"]), volume_of(product["product_name"])
    bodies, rows = set(), []
    for member in rng.sample(range(MEMBERS), count):
        stars = rng.choices([s for s, _ in STARS], [w for _, w in STARS])[0]
        for _ in range(200):
            body = _body(rng, stars, kind, volume)
            if body not in bodies and len(body) <= MAX_BODY:
                break
        else:
            raise RuntimeError(f"상품 {product['product_id']}: 겹치지 않는 문장을 만들지 못했습니다.")
        bodies.add(body)
        created = LAST_DAY - timedelta(days=rng.randrange(365)) + timedelta(
            hours=rng.choices(range(24), (3, 1, 1, 1, 1, 1, 2, 4, 5, 6, 7, 7, 8, 7, 6, 6, 6, 6, 7, 8, 9, 10, 9, 6))[0],
            minutes=rng.randrange(60), seconds=rng.randrange(60))
        rows.append({"member": member, "stars": stars, "body": body,
                     "quantity": rng.choices((1, 2, 3), (85, 12, 3))[0],
                     "ordered_at": created - timedelta(days=rng.randint(3, 20), minutes=rng.randrange(600)),
                     "created_at": created})
    return rows
