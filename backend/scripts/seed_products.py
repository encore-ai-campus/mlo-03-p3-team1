"""Build an isolated SQLite search catalog from the storefront. Never opens the service DB."""
import argparse
import json
from pathlib import Path
import sqlite3
import subprocess
from time import perf_counter

ROOT = Path(__file__).resolve().parents[2]


def catalog():
    js = "import {products} from './frontend/src/stores/services/catalog.js';" \
         "console.log(JSON.stringify(products.map(p=>[p.id,p.keywords])))"
    return json.loads(subprocess.check_output(
        ["node", "--input-type=module", "-e", js], cwd=ROOT
    ))


def records(items, total):
    for i in range(total):
        product_id, keywords = items[i % len(items)]
        suffix = "" if i < len(items) else f" sku{i:08d}"
        yield i + 1, product_id, keywords + suffix


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--rows", type=int, default=500_000)
    args = parser.parse_args()
    items = catalog()
    if args.output.suffix != ".sqlite" or not len(items) <= args.rows <= 1_000_000:
        parser.error(f"새 .sqlite 파일과 {len(items)}~1000000 사이의 행 수를 지정하세요.")
    args.output.touch(exist_ok=False)
    db = sqlite3.connect(args.output)
    try:
        with db:
            db.execute("CREATE TABLE product_search (id INTEGER PRIMARY KEY, product_id INTEGER NOT NULL, search_text TEXT NOT NULL)")
            db.executemany("INSERT INTO product_search VALUES (?, ?, ?)", records(items, args.rows))
        print(db.execute("SELECT COUNT(*), COUNT(DISTINCT product_id) FROM product_search").fetchone())
        sql = "SELECT DISTINCT product_id FROM product_search WHERE search_text LIKE ? ESCAPE '!' ORDER BY product_id LIMIT 100"
        for pattern in ("%립글로우%", "%없는상품%"):
            print(db.execute("EXPLAIN QUERY PLAN " + sql, (pattern,)).fetchall())
            start = perf_counter()
            matches = db.execute(sql, (pattern,)).fetchall()
            print(pattern, len(matches), round((perf_counter() - start) * 1000, 2), "ms")
    finally:
        db.close()


if __name__ == "__main__":
    main()
