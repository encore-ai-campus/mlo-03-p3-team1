# 상품 카탈로그 적재 스크립트(scripts/load_product_catalog.py) 테스트입니다.
# MariaDB 대신 SQLite 메모리 DB에 같은 열 구성의 테이블을 만들어 적재 결과를 확인합니다.
import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.pool import StaticPool

from scripts import load_product_catalog as loader

CATEGORY_TEXT = """카테고리 11 가지

스킨케어 / 스킨/토너, 에센스/세럼/앰플, 크림
더모 코스메틱 / 스킨케어, 바디케어
향수/탈취제 / 향수, 홈프래그런스
"""

SQLITE_DDL = (
    """CREATE TABLE product_categories (
        category_id INTEGER PRIMARY KEY, parent_id INTEGER REFERENCES product_categories (category_id),
        category_name VARCHAR(50) NOT NULL, depth INTEGER NOT NULL, sort_order INTEGER NOT NULL,
        source_disp_cat_no VARCHAR(20), UNIQUE (parent_id, category_name))""",
    """CREATE TABLE products (
        product_id INTEGER PRIMARY KEY AUTOINCREMENT,
        category_id INTEGER NOT NULL REFERENCES product_categories (category_id),
        source VARCHAR(20) NOT NULL, source_goods_no VARCHAR(30) NOT NULL, brand_name VARCHAR(100) NOT NULL,
        product_name VARCHAR(300) NOT NULL, list_price INTEGER NOT NULL, sale_price INTEGER NOT NULL,
        rating_pct DECIMAL(5, 2), review_count INTEGER, review_count_capped BOOLEAN NOT NULL DEFAULT 0,
        flags VARCHAR(200), image_url VARCHAR(500), collected_at DATETIME NOT NULL,
        UNIQUE (source, source_goods_no), CHECK (sale_price <= list_price))""",
    """CREATE TABLE product_category_links (
        product_id INTEGER NOT NULL REFERENCES products (product_id),
        category_id INTEGER NOT NULL REFERENCES product_categories (category_id),
        display_rank INTEGER, collected_at DATETIME NOT NULL, PRIMARY KEY (product_id, category_id))""",
)


def item(goods_no, path, sale=18000, org=24000, rank=1, **extra):
    return {"goods_no": goods_no, "disp_cat_no": "100000100010013", "brand": "테스트랩",
            "name": f"상품 {goods_no}", "list_price": org, "sale_price": sale, "rating_pct": 96.0,
            "review_count": 999, "review_count_capped": True, "flags": ["쿠폰", "증정"],
            "image_url": f"https://image.example/{goods_no}.jpg", "rank": rank,
            "category_path": path, "collected_at": "2026-12-21T08:30:00.123+09:00", **extra}


@pytest.fixture
def categories():
    return loader.parse_categories(CATEGORY_TEXT)


@pytest.fixture
def engine():
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    with engine.begin() as conn:
        for ddl in SQLITE_DDL:
            conn.execute(text(ddl))
    return engine


def test_parse_categories_assigns_stable_ids(categories):
    by_id = {c.category_id: (c.parent_id, c.name, c.depth) for c in categories}

    assert by_id[100] == (None, "스킨케어", 1)
    assert by_id[101] == (100, "스킨/토너", 2)
    assert by_id[103] == (100, "크림", 2)
    assert by_id[200] == (None, "더모 코스메틱", 1)
    assert by_id[201] == (200, "스킨케어", 2)
    assert by_id[300] == (None, "향수/탈취제", 1)
    assert by_id[301] == (300, "향수", 2)
    assert len(categories) == 10


def test_to_rows_matches_ignoring_spaces_and_reports_unmatched(categories):
    items = [
        item("A1", ["스킨케어", "스킨/토너"]),
        item("A2", ["더모코스메틱", "스킨케어", "크림"]),  # 띄어쓰기 차이와 3단계 경로
        item("A3", ["헤어케어", "샴푸"]),
        item("A4", ["스킨케어"]),
        item("A5", ["스킨케어", "크림"], sale=30000, org=20000),
    ]

    rows, unmatched = loader.to_rows(items, loader.category_lookup(categories))

    assert [(r["source_goods_no"], r["category_id"]) for r in rows] == [("A1", 101), ("A2", 201), ("A5", 103)]
    assert unmatched == {"헤어케어 > 샴푸": 1, "스킨케어": 1}
    assert rows[0]["flags"] == "쿠폰,증정"
    assert str(rows[0]["collected_at"]) == "2026-12-20 23:30:00"  # KST → UTC
    assert (rows[2]["list_price"], rows[2]["sale_price"]) == (30000, 30000)


def test_load_inserts_then_updates_without_duplicates(engine, categories):
    lookup = loader.category_lookup(categories)
    first, _ = loader.to_rows([item("A1", ["스킨케어", "스킨/토너"]),
                               item("A1", ["더모 코스메틱", "스킨케어"], rank=5)], lookup)
    with engine.begin() as conn:
        assert loader.load(conn, categories, first) == {"inserted": 1, "updated": 1, "links": 2}

    again, _ = loader.to_rows([item("A1", ["스킨케어", "스킨/토너"], sale=15000, rank=3)], lookup)
    with engine.begin() as conn:
        assert loader.load(conn, categories, again) == {"inserted": 0, "updated": 1, "links": 1}

    with engine.connect() as conn:
        product = conn.execute(text("SELECT category_id, sale_price FROM products")).one()
        links = conn.execute(text(
            "SELECT category_id, display_rank FROM product_category_links ORDER BY category_id")).all()
        category_count = conn.execute(text("SELECT COUNT(*) FROM product_categories")).scalar()
        disp = conn.execute(text(
            "SELECT source_disp_cat_no FROM product_categories WHERE category_id = 101")).scalar()

    assert tuple(product) == (101, 15000)  # 대표 카테고리는 처음 값 유지, 가격은 갱신
    assert [tuple(r) for r in links] == [(101, 3), (201, 5)]
    assert category_count == 10
    assert disp == "100000100010013"


def test_main_without_apply_does_not_touch_database(tmp_path, monkeypatch, capsys):
    source = tmp_path / "products.json"
    source.write_text('[{"goods_no": "A1", "name": "n", "sale_price": 1000, "category_path": ["스킨케어", "크림"]}]',
                      encoding="utf-8")
    monkeypatch.setattr(loader, "apply_to_database", lambda *a: pytest.fail("DB에 접속하면 안 된다"))

    assert loader.main([str(source)]) == 0

    out = capsys.readouterr().out
    assert "대분류 11개" in out
    assert "> 크림: 1건" in out
    assert "--apply" in out
