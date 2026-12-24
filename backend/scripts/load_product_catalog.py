# 카테고리(docs/product_category.txt)와 HAR에서 추출한 상품을 상품 카탈로그 테이블에 적재합니다.
#
# 대상 테이블: sql/modules/product_catalog.sql (product_categories, products, product_category_links)
# 이 스크립트는 테이블을 만들지 않습니다.
#
# 사용 예 (backend/ 에서 실행):
#   python -m scripts.load_product_catalog products.json            # 매칭 결과 요약만 출력 (DB 변경 없음)
#   python -m scripts.load_product_catalog ~/Downloads/har_dir       # HAR 파일·폴더를 바로 추출해 요약
#   python -m scripts.load_product_catalog products.json --apply    # .env의 DB에 적재 (상품번호 기준 추가·갱신)
#   python -m scripts.load_product_catalog --categories-only --apply  # 카테고리만 적재
import argparse
import json
import sys
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import Connection, text

from scripts import extract_oliveyoung_har

SOURCE = "OLIVEYOUNG"
CATEGORY_FILE = Path(__file__).resolve().parents[2] / "docs" / "product_category.txt"
BRAND_MAX, NAME_MAX, FLAGS_MAX, IMAGE_MAX = 100, 300, 200, 500


@dataclass(frozen=True)
class Category:
    category_id: int
    parent_id: int | None
    name: str
    depth: int
    sort_order: int


def normalize(name: str) -> str:
    # 사이트와 문서의 띄어쓰기·대소문자 차이를 무시하고 비교한다. (예: 더모 코스메틱 = 더모코스메틱)
    return "".join(name.split()).lower()


def parse_categories(text_value: str) -> list[Category]:
    # 형식: "대분류 / 하위1, 하위2, ..." 한 줄에 대분류 하나.
    # 이름 안의 "/"(예: 향수/탈취제, 스킨/토너)와 구분하기 위해 앞뒤 공백이 있는 " / "로 나눈다.
    categories = []
    for line in text_value.splitlines():
        if " / " not in line:
            continue
        top, subs = line.split(" / ", 1)
        top_order = sum(1 for c in categories if c.depth == 1) + 1
        top_id = top_order * 100
        categories.append(Category(top_id, None, top.strip(), 1, top_order))
        for order, sub in enumerate((s.strip() for s in subs.split(",") if s.strip()), start=1):
            categories.append(Category(top_id + order, top_id, sub, 2, order))
    return categories


def category_lookup(categories: Iterable[Category]) -> dict[tuple[str, str], Category]:
    tops = {c.category_id: c for c in categories if c.depth == 1}
    return {
        (normalize(tops[c.parent_id].name), normalize(c.name)): c
        for c in categories
        if c.depth == 2
    }


def match_category(path: list[str], lookup: dict[tuple[str, str], Category]) -> Category | None:
    # 사이트 경로가 3단계 이상이어도 앞의 두 단계(대분류 > 하위 품목)로 매칭한다.
    if len(path) < 2:
        return None
    return lookup.get((normalize(path[0]), normalize(path[1])))


def parse_collected_at(value: str | None) -> datetime:
    # HAR 시각(ISO 8601, UTC 포함)을 DB용 naive UTC 시각으로 바꾼다. 없으면 현재 시각을 쓴다.
    if value:
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
            return parsed.astimezone(timezone.utc).replace(tzinfo=None, microsecond=0)
        except ValueError:
            pass
    return datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)


def _clip(value: str | None, limit: int) -> str | None:
    return value[:limit] if value else None


def to_rows(items: Iterable[dict], lookup: dict[tuple[str, str], Category]) -> tuple[list[dict], dict[str, int]]:
    rows, unmatched = [], {}
    for item in items:
        category = match_category(item.get("category_path") or [], lookup)
        if category is None:
            key = " > ".join(item.get("category_path") or []) or "(카테고리 없음)"
            unmatched[key] = unmatched.get(key, 0) + 1
            continue
        sale_price = int(item["sale_price"])
        rows.append({
            "category_id": category.category_id,
            "disp_cat_no": item.get("disp_cat_no"),
            "source": SOURCE,
            "source_goods_no": item["goods_no"],
            "brand_name": _clip(item.get("brand") or "", BRAND_MAX) or "",
            "product_name": _clip(item["name"], NAME_MAX),
            # 정가는 판매가보다 작을 수 없다. (테이블 CHECK 조건)
            "list_price": max(int(item.get("list_price") or sale_price), sale_price),
            "sale_price": sale_price,
            "rating_pct": item.get("rating_pct"),
            "review_count": item.get("review_count"),
            "review_count_capped": bool(item.get("review_count_capped")),
            "flags": _clip(",".join(item.get("flags") or []), FLAGS_MAX),
            "image_url": _clip(item.get("image_url"), IMAGE_MAX),
            "display_rank": item.get("rank"),
            "collected_at": parse_collected_at(item.get("collected_at")),
        })
    return rows, unmatched


def upsert_categories(conn: Connection, categories: Iterable[Category]) -> None:
    # 대분류를 먼저 넣어야 하위 품목의 외래 키가 맞는다.
    for c in sorted(categories, key=lambda c: (c.depth, c.category_id)):
        params = {"category_id": c.category_id, "parent_id": c.parent_id, "category_name": c.name,
                  "depth": c.depth, "sort_order": c.sort_order}
        updated = conn.execute(text(
            "UPDATE product_categories SET parent_id = :parent_id, category_name = :category_name, "
            "depth = :depth, sort_order = :sort_order WHERE category_id = :category_id"
        ), params)
        if updated.rowcount == 0 and conn.execute(text(
            "SELECT 1 FROM product_categories WHERE category_id = :category_id"
        ), params).first() is None:
            conn.execute(text(
                "INSERT INTO product_categories (category_id, parent_id, category_name, depth, sort_order) "
                "VALUES (:category_id, :parent_id, :category_name, :depth, :sort_order)"
            ), params)


def upsert_products(conn: Connection, rows: Iterable[dict]) -> dict[str, int]:
    # DB 종류에 상관없이 동작하도록 조회 후 UPDATE 또는 INSERT 한다. 대표 카테고리는 처음 적재한 값을 유지한다.
    counts = {"inserted": 0, "updated": 0, "links": 0}
    for row in rows:
        product_id = conn.execute(text(
            "SELECT product_id FROM products WHERE source = :source AND source_goods_no = :source_goods_no"
        ), row).scalar()
        if product_id is None:
            conn.execute(text(
                "INSERT INTO products (category_id, source, source_goods_no, brand_name, product_name, list_price, "
                "sale_price, rating_pct, review_count, review_count_capped, flags, image_url, collected_at) "
                "VALUES (:category_id, :source, :source_goods_no, :brand_name, :product_name, :list_price, "
                ":sale_price, :rating_pct, :review_count, :review_count_capped, :flags, :image_url, :collected_at)"
            ), row)
            product_id = conn.execute(text(
                "SELECT product_id FROM products WHERE source = :source AND source_goods_no = :source_goods_no"
            ), row).scalar()
            counts["inserted"] += 1
        else:
            conn.execute(text(
                "UPDATE products SET brand_name = :brand_name, product_name = :product_name, "
                "list_price = :list_price, sale_price = :sale_price, rating_pct = :rating_pct, "
                "review_count = :review_count, review_count_capped = :review_count_capped, flags = :flags, "
                "image_url = :image_url, collected_at = :collected_at "
                "WHERE product_id = :product_id"
            ), {**row, "product_id": product_id})
            counts["updated"] += 1

        link = {"product_id": product_id, "category_id": row["category_id"],
                "display_rank": row["display_rank"], "collected_at": row["collected_at"]}
        updated = conn.execute(text(
            "UPDATE product_category_links SET display_rank = :display_rank, collected_at = :collected_at "
            "WHERE product_id = :product_id AND category_id = :category_id"
        ), link)
        if updated.rowcount == 0 and conn.execute(text(
            "SELECT 1 FROM product_category_links WHERE product_id = :product_id AND category_id = :category_id"
        ), link).first() is None:
            conn.execute(text(
                "INSERT INTO product_category_links (product_id, category_id, display_rank, collected_at) "
                "VALUES (:product_id, :category_id, :display_rank, :collected_at)"
            ), link)
        counts["links"] += 1

        if row["disp_cat_no"]:
            conn.execute(text(
                "UPDATE product_categories SET source_disp_cat_no = :disp_cat_no "
                "WHERE category_id = :category_id AND source_disp_cat_no IS NULL"
            ), row)
    return counts


def load(conn: Connection, categories: list[Category], rows: list[dict]) -> dict[str, int]:
    upsert_categories(conn, categories)
    return upsert_products(conn, rows)


def read_items(paths: Iterable[Path]) -> list[dict]:
    items, har_paths = [], []
    for path in paths:
        if path.suffix.lower() == ".json":
            items.extend(json.loads(path.read_text(encoding="utf-8")))
        else:
            har_paths.append(path)
    if har_paths:
        items.extend(extract_oliveyoung_har.extract(har_paths)[0])
    return items


def apply_to_database(categories: list[Category], rows: list[dict]) -> dict[str, int]:
    # 앱과 같은 .env와 엔진 설정을 쓴다. 한 트랜잭션으로 적재해 실패하면 모두 되돌린다.
    from dotenv import load_dotenv

    load_dotenv(Path(__file__).resolve().parents[1] / ".env")

    from common.database.connection import get_engine

    with get_engine().begin() as conn:
        return load(conn, categories, rows)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="상품 카탈로그(카테고리·상품) 적재")
    parser.add_argument("paths", nargs="*", type=Path, help="추출 JSON, HAR 파일 또는 *.har가 있는 폴더")
    parser.add_argument("--categories-only", action="store_true", help="카테고리만 적재")
    parser.add_argument("--apply", action="store_true", help=".env의 DB에 적재 (상품번호 기준 추가·갱신)")
    args = parser.parse_args(argv)

    if not args.paths and not args.categories_only:
        parser.error("적재할 JSON 또는 HAR 경로를 지정하거나 --categories-only를 사용하세요.")
    missing = [str(p) for p in args.paths if not p.exists()]
    if missing:
        parser.error(f"경로가 없습니다: {', '.join(missing)}")

    categories = parse_categories(CATEGORY_FILE.read_text(encoding="utf-8"))
    tops = sum(1 for c in categories if c.depth == 1)
    print(f"카테고리: 대분류 {tops}개, 하위 품목 {len(categories) - tops}개 ({CATEGORY_FILE.name})")

    rows: list[dict] = []
    if not args.categories_only:
        rows, unmatched = to_rows(read_items(args.paths), category_lookup(categories))
        print(f"상품: 매칭 {len(rows)}건, 미매칭 {sum(unmatched.values())}건")
        by_category: dict[int, int] = {}
        for row in rows:
            by_category[row["category_id"]] = by_category.get(row["category_id"], 0) + 1
        names = {c.category_id: c for c in categories}
        for category_id, count in sorted(by_category.items()):
            c = names[category_id]
            print(f"  [{category_id}] {names[c.parent_id].name} > {c.name}: {count}건")
        for key, count in sorted(unmatched.items()):
            print(f"  미매칭 {key}: {count}건 (docs/product_category.txt에 없는 경로)")

    if args.apply:
        counts = apply_to_database(categories, rows)
        print(f"DB 적재 완료: 상품 추가 {counts['inserted']}건, 갱신 {counts['updated']}건, 진열 {counts['links']}건")
    else:
        print("요약만 출력했습니다. DB에 넣으려면 --apply를 지정하세요.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
