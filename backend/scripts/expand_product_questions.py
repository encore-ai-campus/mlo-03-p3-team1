"""Expand the original product Q&A seed to 30–40 examples per product."""

import argparse
from pathlib import Path

from dotenv import dotenv_values
from sqlalchemy import URL, create_engine, text


QUESTIONS = (
    ("상품", "안녕하세요, 표기된 용량이 궁금합니다.", "상세 페이지에서 어디를 보면 될까요?", "상품정보 제공고시의 용량 또는 중량 항목에서 확인해 주세요."),
    ("성분", "성분표는 어디에 있어요?", "전성분 먼저 보고 구매하려고요!", "상품정보 제공고시의 전성분 항목을 확인해 주세요."),
    ("사용법", "처음 사용하는 사람인데요", "기본 사용 순서가 따로 정해져 있을까요?", "상품정보 제공고시의 사용방법을 참고해 주세요."),
    ("보관", "개봉하고 나면 그냥 상온에 두면 되나요", "보관 조건을 놓칠까 봐 문의 남겨 봅니다.", "상품 포장에 기재된 보관 방법을 따라 주세요."),
    ("상품", "정확한 상품명 확인 요청", "옵션을 고르기 전에 정식 표기명을 확인하고 싶습니다.", "선택한 옵션명과 상품정보 제공고시의 제품 정보를 비교해 주세요."),
    ("사용법", "한 번에 얼마나 쓰는 게 좋을까요?", "처음이라 적정량을 가늠하기 어렵네요.", "사용량은 상품에 표시된 사용방법을 먼저 확인해 주세요."),
    ("성분", "향 관련해서 살짝 궁금한 게 있어요 :)", "향료가 들어갔는지 구매 전에 볼 수 있을까요?", "공개된 전성분 표기를 확인해 주세요."),
    ("상품", "제조국 문의드립니다", "상품정보 중 어느 항목에 표기하는지 알려 주시면 감사하겠습니다.", "상품정보 제공고시의 제조국 항목을 참고해 주세요."),
    ("보관", "개봉 후 사용기한 어디에 적혀 있나요?", "용기에서 못 찾으면 어디를 확인해야 하는지도 궁금해요.", "용기와 상자의 사용기한 표기 및 상품정보 제공고시를 확인해 주세요."),
    ("사용법", "사용 전에 알아둘 거 있나요?", "주의 문구부터 읽고 써 보려고 합니다.", "상품정보 제공고시의 사용할 때의 주의사항을 먼저 읽어 주세요."),
    ("상품", "제조사랑 판매사가 같은 곳인가요", "두 이름이 따로 나오는지 알고 싶습니다.", "상품정보 제공고시에서 제조업자와 책임판매업자 항목을 각각 확인해 주세요."),
    ("상품", "구성품은 어떤 화면에 나오나요~", "본문만 보면 옵션 구성이 헷갈리더라고요.", "상품 상세 설명과 선택한 옵션의 구성 안내를 함께 확인해 주세요."),
    ("보관", "햇빛 드는 선반에 둬도 될지…", "직사광선 관련 주의사항이 적혀 있나요?", "실물 포장에 표시된 보관 조건과 주의사항을 확인해 주세요."),
    ("성분", "전성분 확인 방법 부탁드립니다.", "특정 성분이 있는지 직접 대조하려고 합니다.", "상품정보 제공고시와 실물 포장의 전성분 표기를 참고해 주세요."),
    ("사용법", "다른 제품이랑 같이 써도 될까요?", "같은 루틴에서 사용할 때 확인해야 할 안내가 있나요?", "각 상품의 사용방법과 주의사항을 확인해 주세요."),
    ("상품", "사진 말고 글로 된 정보도 있나요", "사진 속 글씨가 작아서 텍스트로 보고 싶어요.", "상세 페이지의 상품정보 제공고시에서 텍스트 정보를 볼 수 있습니다."),
    ("상품", "고객센터 번호 어디서 봐요?", "상품 자체에 대해서 추가로 물어볼 게 있어요.", "상품정보 제공고시의 소비자상담 관련 전화번호를 확인해 주세요."),
    ("보관", "여행 갈 때 가져가도 괜찮을지요", "이동 중 보관하면서 참고할 조건이 있을까요?", "상품 포장에 적힌 온도와 보관 조건을 확인해 주세요."),
    ("상품", "리뉴얼 제품인지 확인 가능할까요?", "제가 전에 본 포장과 이미지가 조금 달라 보여요.", "현재 선택한 옵션의 상세 설명과 실물 포장 표기를 확인해 주세요."),
    ("사용법", "사용 주기가 나와 있는지 궁금해요", "매일 쓰는지 가끔 쓰는지 상품마다 다르더라고요.", "공식 사용방법에 사용 빈도 안내가 있는지 확인해 주세요."),
    ("상품", "용량 단위만 확인하고 싶습니다.", "그램으로 표기되는지 밀리리터로 표기되는지 어디서 보나요?", "상품정보 제공고시의 용량 또는 중량 항목을 확인해 주세요."),
    ("성분", "상세 페이지 설명이랑 상자 표기가 다르면요?", "어느 표기를 먼저 참고하면 될까요?", "실제로 받은 상품의 상자나 용기 표기를 우선 확인해 주세요."),
    ("상품", "제품 주요 사양이 어디 있죠?", "한눈에 정리된 항목을 찾고 있습니다.", "상품정보 제공고시의 제품 주요 사양 항목을 참고해 주세요."),
    ("보관", "미개봉이면 기한은 어디서 확인하나요", "선물로 살 거라 표시 위치를 미리 알고 싶어요.", "상품 포장에 있는 사용기한 표기를 확인해 주세요."),
    ("사용법", "혹시 안내서가 없어도 사용법 볼 수 있나요?", "온라인에서도 확인할 수 있으면 좋겠어요.", "상품 상세의 상품정보 제공고시에 있는 사용방법을 확인해 주세요."),
    ("상품", "상품 옵션별 차이 확인 부탁드려요", "선택지가 여러 개일 때 구성 차이는 어디에 표시되나요?", "옵션을 선택한 뒤 옵션명과 상세 구성 안내를 확인해 주세요."),
    ("상품", "품질보증 안내가 있는지 알고 싶습니다", "해당 내용이 상세 페이지에 공개돼 있나요?", "상품정보 제공고시의 품질보증기준을 참고해 주세요."),
    ("성분", "구매 전에 성분표만 보고 싶어서요", "모바일에서는 어떤 항목을 찾으면 될까요?", "상품정보 제공고시에서 전성분 항목을 열어 확인해 주세요."),
    ("사용법", "주의사항 확인 한 번만 도와주세요!", "상품 페이지에서 사용법이랑 따로 써 있나요?", "상품정보 제공고시에서 사용방법과 주의사항을 각각 확인해 주세요."),
)

EXTRA_QUESTIONS = (
    ("상품", "상세 페이지에 모델명도 나오나요?", "비슷한 상품이 많아서 이름을 정확히 맞춰 보고 싶어요.", "상품정보 제공고시의 품명 및 모델명 항목을 확인해 주세요."),
    ("보관", "통 옆면 표시가 잘 안 보일 때요", "상자를 먼저 버리기 전에 어떤 표시를 확인해 두면 좋을까요?", "상자의 사용기한과 보관 안내를 먼저 확인해 주세요."),
    ("사용법", "상품에 적힌 설명만 따르면 되겠죠?", "블로그마다 사용법이 달라서 기준을 알고 싶습니다.", "제조사가 상품과 상세 페이지에 제공한 사용방법을 참고해 주세요."),
    ("상품", "상품 사진 위주라 그런지 찾기가 어렵네요", "공식 상품 설명이 모여 있는 메뉴가 따로 있나요?", "상품 상세 화면에서 상품정보 제공고시를 열어 주세요."),
    ("성분", "성분 이름 철자까지 확인하고 싶어요.", "제가 갖고 있는 목록과 하나씩 비교할 예정이에요.", "상품 포장 또는 상품정보 제공고시의 전성분 항목을 비교해 주세요."),
    ("상품", "묶음과 낱개 중 뭘 선택했는지 보는 법?", "장바구니에 담기 전에 한 번 확인해 보려고요.", "상품 상세에서 선택한 옵션명과 수량을 확인해 주세요."),
    ("사용법", "권장 대상이 정해져 있는 제품인가요", "가족이 같이 쓸 예정이라 미리 읽어 두려고 합니다.", "제품 주요 사양과 사용할 때의 주의사항을 함께 확인해 주세요."),
    ("보관", "수령하고 나서 보관 안내부터 보면 될까요?", "상자하고 용기 중 어느 쪽에 보통 적혀 있나요?", "수령한 상품의 상자와 용기에 표시된 보관 안내를 확인해 주세요."),
    ("상품", "선물 포장이 구성에 포함되는지 궁금해요!", "상세 설명에서 어느 부분을 읽어 보면 될까요?", "구성품과 포장 안내는 선택한 옵션의 상세 설명을 확인해 주세요."),
    ("성분", "문의 하나만 남길게요. 성분 정보 위치요!", "상품을 비교하면서 해당 항목만 빠르게 보고 싶네요.", "상품 상세 하단의 상품정보 제공고시에서 전성분 항목을 확인해 주세요."),
)

EXPECTED_PRODUCTS = 11_332
ID_STRIDE = 2**32
# A single line with bound VALUES lets PyMySQL batch executemany into multi-row inserts.
INSERT = text(
    "INSERT INTO product_questions "
    "(is_example, question_id, product_id, created_at, category, title, body, answer, answered_at) "
    "VALUES (:is_example, :id, :product_id, :created_at, :category, :title, :body, :answer, :created_at) "
    "ON DUPLICATE KEY UPDATE question_id = product_questions.question_id"
)


def expand(engine):
    with engine.connect() as conn:
        ids = list(conn.execute(text("""
            SELECT p.product_id FROM products p JOIN product_questions q
              ON q.product_id=p.product_id AND q.is_example=1 AND q.question_id=p.product_id
            ORDER BY p.product_id
        """)).scalars())
        existing_ids = set(conn.execute(text(
            "SELECT question_id FROM product_questions WHERE is_example=1"
        )).scalars())
    if len(ids) != EXPECTED_PRODUCTS or not 0 < ids[0] <= ids[-1] < ID_STRIDE:
        raise ValueError("The original example seed must cover exactly 11,332 supported product IDs.")

    expected_counts = {}
    for start in range(0, len(ids), 200):
        rows = []
        for pid in ids[start:start + 200]:
            total = 30 + pid % 11
            expected_counts[pid] = total
            for slot in range(1, total):
                question_id = slot * ID_STRIDE + pid
                if question_id in existing_ids:
                    continue
                templates = QUESTIONS if slot <= len(QUESTIONS) else EXTRA_QUESTIONS
                category, title, body, answer = templates[(pid + slot) % len(templates)]
                rows.append(dict(is_example=1, id=question_id, product_id=pid, category=category,
                                 title=title, body=body, answer=answer))
        if rows:
            with engine.begin() as conn:
                created_at = conn.scalar(text("SELECT CURRENT_TIMESTAMP"))
                for row in rows:
                    row["created_at"] = created_at
                conn.execute(INSERT, rows)
        if (start // 200) % 5 == 0 or start + 200 >= len(ids):
            print(f"Processed {min(start + 200, len(ids))}/{len(ids)} products", flush=True)

    with engine.connect() as conn:
        counts = dict(conn.execute(text("""
            SELECT product_id, COUNT(*) FROM product_questions WHERE is_example=1 GROUP BY product_id
        """)).all())
    if counts != expected_counts:
        raise RuntimeError("MariaDB example counts do not match the original product set and target.")
    print(f"MariaDB verified {sum(counts.values()):,} examples across {len(counts):,} products "
          f"({min(counts.values())} to {max(counts.values())} each).", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env-file", type=Path, default=Path("backend/.env"))
    parser.add_argument("--apply", action="store_true", required=True)
    args = parser.parse_args()
    settings = dotenv_values(args.env_file)
    url = URL.create(
        "mysql+pymysql", username=settings["DB_USER"], password=settings["DB_PASSWORD"],
        host=settings["DB_HOST"], port=int(settings["DB_PORT"]), database=settings["DB_NAME"],
        query={"charset": "utf8mb4"},
    )
    expand(create_engine(url, connect_args={"connect_timeout": 5}, pool_pre_ping=True))


if __name__ == "__main__":
    main()
