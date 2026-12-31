# 브라우저에서 직접 저장한 원본 자료 HAR 파일에서 카테고리 상품 목록만 추출합니다.
#
# 이 스크립트는 사이트에 요청을 보내지 않습니다. HAR에 이미 저장된 응답 본문만 읽고,
# 요청 헤더·쿠키·세션 값은 읽지도 출력하지도 않습니다. HAR 파일은 Git에 올리지 않습니다.
#
# 사용 예 (backend/ 에서 실행):
#   python -m scripts.extract_oliveyoung_har ~/Downloads/oliveyoung.har                 # 요약만 출력
#   python -m scripts.extract_oliveyoung_har ~/Downloads/har_dir --output products.json  # 폴더 안 *.har 전부 추출
import argparse
import html
import json
import re
import sys
from collections.abc import Iterable, Iterator
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

LIST_PATH = "/store/display/getMCategoryList.do"

_TITLE = re.compile(r"<title>(.*?)</title>", re.S | re.I)
_ITEM = re.compile(r"<li\s+criteo-goods=\"[^\"]*\".*?</li>", re.S | re.I)
_GOODS_NO = re.compile(r'data-ref-goodsNo="([^"]+)"', re.I)
_DISP_CAT_NO = re.compile(r'data-ref-dispCatNo="([^"]+)"', re.I)
_BRAND = re.compile(r'class="tx_brand">(.*?)</span>', re.S)
_NAME = re.compile(r'class="tx_name">(.*?)</p>', re.S)
_ORG_PRICE = re.compile(r'class="tx_org"><span class="tx_num">([\d,]+)')
_CUR_PRICE = re.compile(r'class="tx_cur"><span class="tx_num">([\d,]+)')
_RATING = re.compile(r'class="point" style="width:([\d.]+)%')
_REVIEWS = re.compile(r"</span></span>\(([\d,]+)(\+?)\)")
_FLAG = re.compile(r'class="icon_flag [^"]*">(.*?)</span>', re.S)
_IMAGE = re.compile(r'<img src="([^"]+)"')
_RANK = re.compile(r'data-number="(\d+)"')


def _search(pattern: re.Pattern, text: str) -> str | None:
    match = pattern.search(text)
    return match.group(1) if match else None


def _text(value: str | None) -> str:
    # 태그를 지우고 HTML 엔티티를 풀어 공백을 하나로 정리한다.
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", value or ""))).strip()


def _number(value: str | None) -> int | None:
    return int(value.replace(",", "")) if value else None


def parse_category_path(page: str) -> list[str]:
    # 제목 형식: "스킨케어 > 스킨/토너 | 원본 사이트"
    title = _search(_TITLE, page)
    if not title:
        return []
    title = html.unescape(title)
    return [part for part in (_text(p) for p in title.split("|")[0].split(">")) if part]


def parse_item(block: str) -> dict | None:
    goods_no = _search(_GOODS_NO, block)
    sale_price = _number(_search(_CUR_PRICE, block))
    name = _text(_search(_NAME, block))
    if not goods_no or sale_price is None or not name:
        return None
    reviews = _REVIEWS.search(block)
    rating = _search(_RATING, block)
    return {
        "goods_no": goods_no,
        "disp_cat_no": _search(_DISP_CAT_NO, block),
        "brand": _text(_search(_BRAND, block)),
        "name": name,
        # 할인이 없으면 정가 표시가 없으므로 판매가를 정가로 쓴다.
        "list_price": _number(_search(_ORG_PRICE, block)) or sale_price,
        "sale_price": sale_price,
        "rating_pct": float(rating) if rating else None,
        # 화면에 "999+"처럼 상한만 보이면 999를 저장하고 capped로 표시한다.
        "review_count": _number(reviews.group(1)) if reviews else None,
        "review_count_capped": bool(reviews and reviews.group(2)),
        "flags": [_text(flag) for flag in _FLAG.findall(block)],
        "image_url": _search(_IMAGE, block),
        "rank": _number(_search(_RANK, block)),
    }


def parse_list_page(page: str) -> list[dict]:
    path = parse_category_path(page)
    items = []
    for block in _ITEM.findall(page):
        item = parse_item(block)
        if item:
            item["category_path"] = path
            items.append(item)
    return items


def iter_list_pages(har: dict) -> Iterator[tuple[str, str, str | None]]:
    # 요청 URL, 요청 시각, 응답 본문만 사용한다. headers, cookies 항목은 읽지 않는다.
    for entry in har.get("log", {}).get("entries", []):
        url = entry.get("request", {}).get("url", "")
        content = entry.get("response", {}).get("content", {})
        text = content.get("text") or ""
        if urlsplit(url).path == LIST_PATH and text and content.get("encoding") != "base64":
            yield url, text, entry.get("startedDateTime")


def har_files(paths: Iterable[Path]) -> list[Path]:
    files = []
    for path in paths:
        files.extend(sorted(path.glob("*.har")) if path.is_dir() else [path])
    return files


def extract(paths: Iterable[Path]) -> tuple[list[dict], dict]:
    products: dict[tuple[str, str], dict] = {}
    stats = {"files": 0, "pages": 0, "items": 0}
    for file in har_files(paths):
        stats["files"] += 1
        har = json.loads(file.read_text(encoding="utf-8"))
        for url, page, started_at in iter_list_pages(har):
            stats["pages"] += 1
            page_cat = parse_qs(urlsplit(url).query).get("dispCatNo", [None])[0]
            for item in parse_list_page(page):
                stats["items"] += 1
                item["disp_cat_no"] = item["disp_cat_no"] or page_cat
                item["collected_at"] = started_at
                # 같은 상품이 여러 카테고리에 진열될 수 있어 (상품, 카테고리) 단위로 중복을 없앤다.
                products[(item["goods_no"], " > ".join(item["category_path"]))] = item
    return list(products.values()), stats


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="원본 자료 HAR 파일에서 카테고리 상품 목록 추출")
    parser.add_argument("paths", nargs="+", type=Path, help="HAR 파일 또는 *.har가 있는 폴더")
    parser.add_argument("--output", type=Path, help="추출 결과를 저장할 JSON 파일 경로")
    args = parser.parse_args(argv)

    missing = [str(p) for p in args.paths if not p.exists()]
    if missing:
        parser.error(f"경로가 없습니다: {', '.join(missing)}")

    products, stats = extract(args.paths)
    print(f"HAR {stats['files']}개, 목록 페이지 {stats['pages']}개, 상품 {stats['items']}건 → 중복 제거 {len(products)}건")
    by_category: dict[str, int] = {}
    for item in products:
        key = " > ".join(item["category_path"]) or "(카테고리 없음)"
        by_category[key] = by_category.get(key, 0) + 1
    for key, count in sorted(by_category.items()):
        print(f"  {key}: {count}건")

    if args.output:
        args.output.write_text(json.dumps(products, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"JSON 저장: {args.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
