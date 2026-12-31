# 원본 자료 HAR 상품 목록 추출 스크립트(scripts/extract_oliveyoung_har.py) 테스트입니다.
# 실제 HAR 대신 같은 마크업 구조의 가상 상품으로 만든 최소 HAR을 사용합니다.
import json

from scripts import extract_oliveyoung_har as extractor

LIST_URL = "https://www.oliveyoung.co.kr/store/display/getMCategoryList.do?dispCatNo=100000100010013"


def item_html(goods_no, number, brand, name, cur, org=None, reviews="(12)", flags=("쿠폰",)):
    org_html = f'<span class="tx_org"><span class="tx_num">{org}</span>원 </span>' if org else ""
    flag_html = "".join(f'<span class="icon_flag coupon">{f}</span>' for f in flags)
    return (
        f'<li criteo-goods="{goods_no}001" class="" data-index="{number - 1}" data-number="{number}">'
        f'<div class="prd_info "><a href="#" class="prd_thumb " data-ref-goodsNo="{goods_no}" '
        f'data-ref-dispCatNo="100000100010013"><img src="https://image.example/{goods_no}.jpg" alt=""></a>'
        f'<div class="prd_name"><a href="#"><span class="tx_brand">{brand}</span>'
        f'<p class="tx_name">{name}</p></a></div>'
        f'<p class="prd_price">{org_html}<span class="tx_cur"><span class="tx_num">{cur}</span>원 </span></p>'
        f'<p class="prd_flag">{flag_html}</p>'
        f'<p class="prd_point_area tx_num"><span class="review_point"><span class="point" '
        f'style="width:96.0%">10점만점에 5.5점</span></span>{reviews}</p></div></li>'
    )


PAGE = (
    "<html><head><title>스킨케어 &gt; 스킨/토너 | 예시 쇼핑몰</title></head><body><ul class=\"cate_prd_list\">"
    + item_html("A000000000001", 1, "테스트랩", "[기획] 수분 토너 200ml", "18,000", org="24,000", reviews="(999+)")
    + item_html("A000000000002", 2, "샘플코스", "약산성 스킨 150ml", "12,000", flags=())
    + "</ul></body></html>"
)


def har(*pages, extra_entries=()):
    entries = [
        {
            "request": {"url": url, "headers": [{"name": "Cookie", "value": "secret"}], "cookies": []},
            "response": {"content": {"mimeType": "text/html", "text": text}},
        }
        for url, text in pages
    ]
    return {"log": {"entries": entries + list(extra_entries)}}


def test_parse_list_page_extracts_fields():
    items = extractor.parse_list_page(PAGE)

    assert [item["goods_no"] for item in items] == ["A000000000001", "A000000000002"]
    first, second = items
    assert first["category_path"] == ["스킨케어", "스킨/토너"]
    assert first["brand"] == "테스트랩"
    assert first["name"] == "[기획] 수분 토너 200ml"
    assert (first["list_price"], first["sale_price"]) == (24000, 18000)
    assert first["rating_pct"] == 96.0
    assert (first["review_count"], first["review_count_capped"]) == (999, True)
    assert first["flags"] == ["쿠폰"]
    assert first["image_url"] == "https://image.example/A000000000001.jpg"
    assert first["rank"] == 1
    # 할인이 없으면 판매가를 정가로 쓴다.
    assert (second["list_price"], second["sale_price"]) == (12000, 12000)
    assert (second["review_count"], second["review_count_capped"]) == (12, False)
    assert second["flags"] == []


def test_extract_dedupes_and_ignores_other_entries(tmp_path):
    other = {"request": {"url": "https://www.oliveyoung.co.kr/store/main/main.do"},
             "response": {"content": {"text": PAGE}}}
    (tmp_path / "a.har").write_text(json.dumps(har((LIST_URL, PAGE), extra_entries=[other])), encoding="utf-8")
    (tmp_path / "b.har").write_text(json.dumps(har((LIST_URL + "&pageIdx=1", PAGE))), encoding="utf-8")
    (tmp_path / "note.txt").write_text("ignored", encoding="utf-8")

    products, stats = extractor.extract([tmp_path])

    assert stats == {"files": 2, "pages": 2, "items": 4}
    assert sorted(p["goods_no"] for p in products) == ["A000000000001", "A000000000002"]


def test_main_writes_json_without_cookie_values(tmp_path, capsys):
    source = tmp_path / "list.har"
    source.write_text(json.dumps(har((LIST_URL, PAGE))), encoding="utf-8")
    output = tmp_path / "products.json"

    assert extractor.main([str(source), "--output", str(output)]) == 0

    saved = output.read_text(encoding="utf-8")
    assert len(json.loads(saved)) == 2
    assert "secret" not in saved
    assert "스킨케어 > 스킨/토너: 2건" in capsys.readouterr().out
