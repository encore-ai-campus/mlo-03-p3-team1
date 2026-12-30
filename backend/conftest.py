# 테스트에서 공통으로 사용할 설정과 픽스처를 정의합니다.
from contextlib import contextmanager
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, text
from sqlalchemy.pool import StaticPool

from common.database.dependencies import get_db_engine


class FakeEngine:
    # 실제 DB 없이 서비스의 engine.begin() 호출을 대신한다. Repository는 테스트에서 monkeypatch로 교체한다.
    @contextmanager
    def begin(self):
        yield object()


@pytest.fixture
def fake_engine() -> FakeEngine:
    return FakeEngine()


@pytest.fixture
def target_app():
    # 기본은 통합 앱이다. 서비스 단독 앱으로 검사하려면 그 서비스의 tests/conftest.py에서 바꾼다.
    # 다른 서비스의 import 오류가 단독 테스트에 번지지 않도록 여기서 불러온다.
    from app.main import app
    return app


@pytest.fixture
def client(target_app):
    with TestClient(target_app) as test_client:
        yield test_client
    target_app.dependency_overrides.clear()


@pytest.fixture
def catalog_engine(target_app):
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})

    @event.listens_for(engine, "connect")
    def add_mariadb_functions(dbapi_connection, _):
        dbapi_connection.create_function("GREATEST", -1, max)
        dbapi_connection.create_function("UNIX_TIMESTAMP", 1, lambda value: value and int(
            datetime.fromisoformat(value).replace(tzinfo=timezone.utc).timestamp()))

    with engine.begin() as conn:
        conn.execute(text("""CREATE TABLE product_categories (
            category_id INTEGER PRIMARY KEY, parent_id INTEGER, category_name TEXT NOT NULL,
            sort_order INTEGER NOT NULL DEFAULT 0)"""))
        conn.execute(text("""CREATE TABLE products (
            product_id INTEGER PRIMARY KEY, category_id INTEGER NOT NULL, brand_name TEXT NOT NULL,
            product_name TEXT NOT NULL, list_price INTEGER NOT NULL, sale_price INTEGER NOT NULL, flags TEXT,
            review_count INTEGER, image_url TEXT, rating_pct REAL, review_count_capped INTEGER NOT NULL DEFAULT 0)"""))
        conn.execute(text("""CREATE TABLE product_disclosures (
            product_id INTEGER PRIMARY KEY, volume_or_weight TEXT, product_specification TEXT,
            shelf_life TEXT, directions TEXT, manufacturer TEXT, responsible_seller TEXT,
            customized_seller TEXT, country_of_origin TEXT, ingredients TEXT,
            functional_cosmetic_status TEXT, precautions TEXT, quality_guarantee TEXT,
            customer_service_phone TEXT,
            origin TEXT NOT NULL DEFAULT 'GENERATED',
            updated_at TEXT NOT NULL DEFAULT '2026-12-28 07:48:55')"""))
        conn.execute(text("""CREATE TABLE product_category_links (
            product_id INTEGER, category_id INTEGER, display_rank INTEGER)"""))
        conn.execute(text("""CREATE TABLE reviews (
            created_at TEXT, user_id INTEGER, order_id INTEGER, product_id INTEGER, stars INTEGER, body TEXT,
            review_id INTEGER PRIMARY KEY)"""))
        conn.execute(text("CREATE TABLE users (user_id INTEGER PRIMARY KEY, email TEXT)"))
        conn.execute(text("""CREATE TABLE inquiries (
            inquiry_id INTEGER PRIMARY KEY, created_at TEXT, user_id INTEGER, product_id INTEGER, category TEXT,
            title TEXT, body TEXT, answer TEXT, answered_at TEXT, is_public INTEGER NOT NULL DEFAULT 0)"""))
        conn.execute(text("""CREATE TABLE product_questions (
            is_example INTEGER, question_id INTEGER, product_id INTEGER, created_at TEXT, category TEXT,
            title TEXT, body TEXT, answer TEXT, answered_at TEXT, PRIMARY KEY (is_example, question_id))"""))
        conn.execute(text("CREATE TABLE wishlists (product_id INTEGER)"))
        # 온라인 재고는 물류센터 재고 합계다. 매장(ST-1) 재고는 온라인 재고에 들어가지 않는다.
        conn.execute(text("""CREATE TABLE warehouse (warehouse_id TEXT PRIMARY KEY, name TEXT, facility_type TEXT,
            region_id INTEGER, address TEXT, latitude REAL, longitude REAL)"""))
        conn.execute(text("""INSERT INTO warehouse VALUES
            ('DC-1', '중앙', '중앙 물류센터', 1, '경기도 이천시', 37.2, 127.4),
            ('RC-1', '지역', '지역 물류센터', 1, '경기도 용인시', 37.2, 127.1),
            ('ST-1', '올리브영 강남점', '오프라인 매장', 1, '서울특별시 강남구 강남대로 1', 37.5, 127.0),
            ('ST-2', '올리브영 수원역점', '오프라인 매장', 1, '경기도 수원시 팔달구 덕영대로 1', 37.26, 127.0),
            ('ST-3', '올리브영 영통점', '오프라인 매장', 1, '경기도 수원시 영통구 봉영로 1', 37.25, 127.07),
            ('ST-4', '올리브영 수원 인계점', '오프라인 매장', 1, '경기도 수원시 팔달구 효원로 1', 37.26, 127.03),
            ('ST-5', '올리브영 부산서면점', '오프라인 매장', 4, '부산광역시 부산진구 중앙대로 1', 35.15, 129.05)"""))
        conn.execute(text("CREATE TABLE warehouse_stock (warehouse_id TEXT, product_id INTEGER, quantity INTEGER)"))
        conn.execute(text("""INSERT INTO warehouse_stock VALUES
            ('DC-1', 1, 4), ('RC-1', 1, 3), ('ST-1', 1, 50), ('ST-1', 2, 9), ('ST-3', 1, 2), ('ST-4', 1, 7)"""))
        conn.execute(text("""INSERT INTO product_categories (category_id, parent_id, category_name) VALUES
            (100, NULL, '스킨케어'), (103, 100, '크림'), (1100, NULL, '더모 코스메틱'), (1101, 1100, '바디케어')"""))
        conn.execute(text("""INSERT INTO products VALUES
            (1, 103, '라운드랩', '독도 수분 크림 80ml', 20000, 15000, '쿠폰,증정', 10, 'https://image.example/1.jpg', 92.4, 0),
            (2, 103, 'Torriden', 'DIVE-IN 세럼 100%_A', 20000, 20000, NULL, NULL, NULL, NULL, 0),
            (3, 1101, '피지오겔', '데일리 바디 로션', 18000, 9000, '오늘드림', 999, NULL, 80, 1)"""))
        conn.execute(text("INSERT INTO users VALUES (1, 'alice@example.com'), (2, 'b@example.com'), (3, 'bob@example.com')"))
        conn.execute(text("""INSERT INTO reviews VALUES
            ('2026-12-01 10:00:00', 1, 11, 1, 5, '촉촉해요', 1), ('2026-12-03 09:00:00', 2, 12, 1, 4, '무난해요', 2)"""))
        conn.execute(text("""INSERT INTO inquiries VALUES
            (1, '2026-12-01', 1, 1, '성분', '비공개 질문', '내용1', NULL, NULL, 0),
            (2, '2026-12-02', 2, 1, '사용법', '공개 질문', '내용2', '하루 두 번', '2026-12-03', 1),
            (3, '2026-12-02', 1, NULL, '배송', '1:1 문의', '내용3', NULL, NULL, 0)"""))
        conn.execute(text("INSERT INTO wishlists VALUES (1)"))
        conn.execute(text("INSERT INTO product_category_links VALUES (1, 103, 1), (1, 1101, 2), (3, 1101, 1)"))
    target_app.dependency_overrides[get_db_engine] = lambda: engine
    yield engine
    engine.dispose()


@pytest.fixture
def shipment_db(tmp_path):
    """출고 작업 테이블이 있는 SQLite. 잠금과 동시 요청은 MariaDB에서 따로 확인한다."""
    engine = create_engine(f"sqlite:///{tmp_path / 'shipment.db'}")

    @event.listens_for(engine, "before_cursor_execute", retval=True)
    def adapt_lock_syntax(conn, cursor, statement, parameters, context, executemany):
        return statement.replace(" FOR UPDATE", ""), parameters

    with engine.begin() as c:
        for sql in (
            "CREATE TABLE orders (order_id INTEGER PRIMARY KEY, stage)",
            "INSERT INTO orders VALUES (7,0),(8,0)",
            "CREATE TABLE stock_movements (movement_id INTEGER PRIMARY KEY, warehouse_id, product_id, quantity, reason, order_id)",
            "CREATE TABLE stock_lot_movements (movement_id, product_id, lot_id, quantity)",
            """CREATE TABLE shipments (shipment_id INTEGER PRIMARY KEY, order_id UNIQUE, warehouse_id, status,
                   status_changed_at, item_count, total_quantity, promised_ship_at, claimed_by, claimed_until, created_at)""",
            "CREATE TABLE shipment_items (shipment_id, line_no, product_id, lot_id, quantity, PRIMARY KEY (shipment_id, line_no))",
            """CREATE TABLE logistics_outbox (id PRIMARY KEY, aggregatetype, aggregateid, type, payload, created_at,
                   UNIQUE (aggregateid, type))""",
            "CREATE TABLE logistics_settings (setting_key PRIMARY KEY, setting_value, updated_at, updated_by)",
            "CREATE TABLE warehouse (warehouse_id PRIMARY KEY, name, facility_type)",
            """INSERT INTO warehouse VALUES ('DC-1','이천','중앙 물류센터'),('MFC-1','강남','지역 물류센터'),
                   ('ST-1','명동','오프라인 매장')""",
            "CREATE TABLE warehouse_workforce (warehouse_id, task, worker_count, PRIMARY KEY (warehouse_id, task))",
            "CREATE TABLE products (product_id INTEGER PRIMARY KEY, product_name)",
            "INSERT INTO products VALUES (12,'크림'),(906,'토너')",
            "CREATE TABLE inventory_lots (lot_id INTEGER PRIMARY KEY, lot_code, expires_on)",
            "CREATE TABLE admin_users (admin_id INTEGER PRIMARY KEY, name, email, is_active)",
            "INSERT INTO admin_users VALUES (3,'담당자','admin@example.com',1),(4,'이전 담당자','old@example.com',0)",
        ):
            c.execute(text(sql))
    yield engine
    engine.dispose()
