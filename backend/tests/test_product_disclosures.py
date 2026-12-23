from scripts.generate_product_disclosures import disclosure_for, profile_for


def test_disclosure_matches_product_type_and_is_reproducible():
    toner = disclosure_for((1, 101, "브랜드A", "보습 토너 170ml"))
    lip = disclosure_for((2, 501, "브랜드A", "컬러 립 틴트 4ml"))
    tool = disclosure_for((3, 601, "브랜드B", "메이크업 브러시"))

    assert toner == disclosure_for((1, 101, "브랜드A", "보습 토너 170ml"))
    assert toner["volume_or_weight"] == "본품 170ml"
    assert "소듐하이알루로네이트" in toner["ingredients"]
    assert "칸데릴라왁스" in lip["ingredients"]
    assert "적색202호" in lip["ingredients"]
    assert "소듐하이알루로네이트" not in lip["ingredients"]
    assert tool["ingredients"].startswith("해당 없음")
    assert all(isinstance(value, (str, int)) and value for value in lip.values())


def test_manufacturers_are_limited_to_two_per_brand():
    disclosures = [disclosure_for((product_id, 501, "같은브랜드", "립틴트 4ml")) for product_id in range(1, 21)]
    assert len({row["manufacturer"] for row in disclosures}) <= 2
    assert len({row["responsible_seller"] for row in disclosures}) == 1
    assert len({row["customer_service_phone"] for row in disclosures}) == 1


def test_category_specific_profiles():
    assert profile_for(501, "립 틴트") == "lip"
    assert profile_for(901, "샴푸") == "hair"
    assert profile_for(902, "트리트먼트") == "hair_conditioner"
    assert profile_for(1001, "바디 워시") == "body_wash"
    assert profile_for(302, "클렌징 오일") == "cleansing_oil"
    assert profile_for(803, "네일 스티커") == "tool"
