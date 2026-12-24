"""Generate category-aware product notices for existing products.

Run from backend/: python -m scripts.generate_product_disclosures --apply
Without --apply, prints a summary and samples without changing the database.
"""

import argparse
import hashlib
import re
from pathlib import Path

from sqlalchemy import text

from common.database.connection import get_engine


MANUFACTURERS = (
    "(주)라온코스랩", "(주)다온바이오랩", "(주)세린코스메틱", "(주)모아뷰티랩",
    "(주)해온코스", "(주)온유화장품", "(주)미래코스랩", "(주)아르케뷰티",
    "(주)베르나코스", "(주)루미코스랩", "(주)윤슬화장품", "(주)소담뷰티랩",
    "(주)엘리코스", "(주)비아코스메틱", "(주)리움화장품", "(주)하린뷰티랩",
)

SKIN_BASE = (
    "정제수", "글리세린", "부틸렌글라이콜", "프로판다이올", "다이프로필렌글라이콜",
    "1,2-헥산다이올", "베타인", "판테놀", "알란토인", "소듐하이알루로네이트",
    "에틸헥실글리세린", "카프릴릴글라이콜", "하이드록시아세토페논", "카보머",
    "알지닌", "다이소듐이디티에이", "토코페롤", "펜틸렌글라이콜",
    "하이드로제네이티드레시틴", "스쿠알란",
)
SKIN_PROFILES = {
    "toner": ("나이아신아마이드", "트레할로오스", "하이드록시에틸셀룰로오스", "베타-글루칸", "소듐피씨에이", "알로에베라잎추출물", "병풀추출물", "마데카소사이드", "글루코노락톤", "폴리글리세릴-10라우레이트", "시트릭애씨드", "소듐시트레이트"),
    "serum": ("나이아신아마이드", "아데노신", "히알루로닉애씨드", "하이드롤라이즈드하이알루로닉애씨드", "세라마이드엔피", "베타-글루칸", "병풀추출물", "마데카소사이드", "스쿠알렌", "폴리글리세릴-10스테아레이트", "잔탄검", "소듐폴리아크릴레이트"),
    "cream": ("세테아릴알코올", "카프릴릭/카프릭트라이글리세라이드", "시어버터", "세라마이드엔피", "콜레스테롤", "팔미틱애씨드", "스테아릭애씨드", "글리세릴스테아레이트", "폴리글리세릴-3메틸글루코오스다이스테아레이트", "다이메티콘", "베타-글루칸", "잔탄검"),
    "mask": ("나이아신아마이드", "알로에베라잎추출물", "병풀추출물", "마데카소사이드", "베타-글루칸", "히알루로닉애씨드", "폴리솔베이트60", "하이드록시에틸셀룰로오스", "잔탄검", "소듐피씨에이", "시트릭애씨드", "소듐시트레이트"),
    "cleanser": ("코코-글루코사이드", "소듐코코일이세티오네이트", "코카미도프로필베타인", "라우릴글루코사이드", "글리세릴올리에이트", "폴리쿼터늄-7", "소듐클로라이드", "시트릭애씨드", "소듐벤조에이트", "포타슘솔베이트", "하이드록시에틸셀룰로오스", "알로에베라잎추출물"),
    "sun": ("에칠헥실메톡시신나메이트", "에칠헥실살리실레이트", "부틸메톡시디벤조일메탄", "다이메티콘", "세테아릴알코올", "글리세릴스테아레이트", "티타늄디옥사이드", "실리카", "폴리글리세릴-3메틸글루코오스다이스테아레이트", "잔탄검", "알루미늄하이드록사이드", "스테아릭애씨드"),
    "hair": ("코카미도프로필베타인", "소듐라우레스설페이트", "폴리쿼터늄-10", "다이메티콘", "하이드롤라이즈드케라틴", "아르간커넬오일", "시트릭애씨드", "소듐클로라이드", "소듐벤조에이트", "판테놀", "멘톨", "향료"),
    "body": ("카프릴릭/카프릭트라이글리세라이드", "세테아릴알코올", "시어버터", "글리세릴스테아레이트", "다이메티콘", "마카다미아씨오일", "알로에베라잎추출물", "세라마이드엔피", "폴리솔베이트60", "잔탄검", "시트릭애씨드", "향료"),
    "hair_conditioner": ("세테아릴알코올", "베헨트라이모늄클로라이드", "스테아릴알코올", "아모다이메티콘", "하이드롤라이즈드케라틴", "아르간커넬오일", "하이드로제네이티드폴리데센", "세트리모늄클로라이드", "폴리쿼터늄-10", "시트릭애씨드", "소듐벤조에이트", "향료"),
    "body_wash": ("소듐라우레스설페이트", "코카미도프로필베타인", "코코-글루코사이드", "라우릴글루코사이드", "글리세릴올리에이트", "폴리쿼터늄-7", "소듐클로라이드", "시트릭애씨드", "소듐벤조에이트", "알로에베라잎추출물", "하이드록시에틸셀룰로오스", "향료"),
    "deodorant": ("알루미늄클로로하이드레이트", "다이메티콘", "징크리시놀리에이트", "트라이에틸시트레이트", "세테아릴알코올", "폴리솔베이트20", "소듐시트레이트", "시트릭애씨드", "알로에베라잎추출물", "잔탄검", "소듐벤조에이트", "향료"),
}
MAKEUP_BASE = (
    "다이메티콘", "트라이메틸실록시실리케이트", "아이소도데케인", "실리카",
    "폴리부텐", "하이드로제네이티드폴리아이소부텐", "옥틸도데칸올", "합성왁스",
    "마이크로크리스탈린왁스", "토코페릴아세테이트", "에틸헥실글리세린",
    "카프릴릴글라이콜", "티타늄디옥사이드", "황색산화철", "적색산화철",
    "흑색산화철", "마이카", "틴옥사이드", "알루미늄하이드록사이드",
    "1,2-헥산다이올",
)
MAKEUP_PROFILES = {
    "lip": ("다이아이소스테아릴말레이트", "비스-다이글리세릴폴리아실아디페이트-2", "하이드로제네이티드폴리데센", "칸데릴라왁스", "호호바씨오일", "폴리글리세릴-2트라이아이소스테아레이트", "솔비탄아이소스테아레이트", "적색202호", "적색227호", "황색5호", "스위트아몬드오일", "향료"),
    "eye": ("탤크", "보론나이트라이드", "칼슘알루미늄보로실리케이트", "합성플루오르플로고파이트", "마그네슘스테아레이트", "징크스테아레이트", "트라이에톡시카프릴릴실레인", "울트라마린", "적색226호", "페녹시에탄올", "폴리글리세릴-2트라이아이소스테아레이트", "카프릴릭/카프릭트라이글리세라이드"),
    "base": ("정제수", "글리세린", "부틸렌글라이콜", "아이소헥사데칸", "세틸피이지/피피지-10/1다이메티콘", "폴리메틸메타크릴레이트", "나이아신아마이드", "징크옥사이드", "트라이에톡시카프릴릴실레인", "소듐클로라이드", "하이드로제네이티드레시틴", "향료"),
}
NAIL_INGREDIENTS = (
    "에틸아세테이트", "부틸아세테이트", "나이트로셀룰로오스", "아디픽애씨드/네오펜틸글라이콜/트라이멜리틱안하이드라이드코폴리머",
    "아이소프로필알코올", "트라이페닐포스페이트", "스테아랄코늄벤토나이트", "실리카",
    "아크릴레이트코폴리머", "다이메티콘", "토코페롤", "티타늄디옥사이드",
    "적색산화철", "황색산화철", "흑색산화철", "마이카", "부틸렌글라이콜",
    "1,2-헥산다이올", "에틸헥실글리세린", "향료", "다이프로필렌글라이콜다이벤조에이트",
    "아세틸트라이부틸시트레이트", "아이소프로필미리스테이트", "스타이렌/아크릴레이트코폴리머",
    "칼슘알루미늄보로실리케이트", "틴옥사이드", "적색202호", "울트라마린",
    "트라이메틸펜타닐다이아이소부티레이트", "벤조페논-1",
)
FRAGRANCE_INGREDIENTS = (
    "에탄올", "정제수", "향료", "다이프로필렌글라이콜", "프로판다이올",
    "리모넨", "리날룰", "시트랄", "제라니올", "시트로넬올", "벤질벤조에이트",
    "헥실신남알", "알파-아이소메틸아이오논", "쿠마린", "유제놀", "파네솔",
    "벤질알코올", "에틸헥실메톡시신나메이트", "토코페롤", "부틸렌글라이콜",
    "벤질살리실레이트", "하이드록시시트로넬알", "아밀신남알", "아니스알코올",
    "신남알", "신나밀알코올", "벤질신나메이트", "아이소유제놀",
    "메틸2-옥티노에이트", "알파-터피넨",
)
CLEANSING_OIL_INGREDIENTS = (
    "에틸헥실팔미테이트", "카프릴릭/카프릭트라이글리세라이드", "아이소프로필미리스테이트",
    "폴리글리세릴-4올리에이트", "피이지-20글리세릴트라이아이소스테아레이트", "해바라기씨오일",
    "호호바씨오일", "올리브오일", "토코페롤", "스쿠알란", "다이카프릴릴카보네이트",
    "에틸헥실글리세린", "카프릴릴글라이콜", "부틸렌글라이콜", "글리세린", "정제수",
    "1,2-헥산다이올", "폴리솔베이트80", "솔비탄올리에이트", "향료",
)
HAIR_OIL_INGREDIENTS = (
    "사이클로펜타실록세인", "다이메티콘", "다이메티콘올", "아르간커넬오일",
    "마카다미아씨오일", "호호바씨오일", "동백나무씨오일", "스쿠알란",
    "아이소도데케인", "카프릴릭/카프릭트라이글리세라이드", "토코페롤",
    "하이드롤라이즈드케라틴", "판테놀", "에틸헥실글리세린", "부틸렌글라이콜",
    "1,2-헥산다이올", "폴리쿼터늄-10", "세테아릴알코올", "시트릭애씨드", "향료",
    "페닐트라이메티콘", "사이클로헥사실록세인", "올리브오일", "아보카도오일",
    "하이드롤라이즈드실크", "세라마이드엔피", "라벤더오일", "로즈마리잎오일",
    "하이드로제네이티드폴리데센", "리날룰",
)

QUALITY = "본 제품에 이상이 있을 경우 소비자분쟁해결기준에 따라 교환 또는 환불해 드립니다."
PRECAUTIONS = (
    "1) 사용 중 또는 사용 후 붉은 반점, 부어오름, 가려움증 등의 이상이 생기면 전문가와 상담할 것. "
    "2) 상처가 있는 부위에는 사용을 자제할 것. "
    "3) 어린이의 손이 닿지 않는 곳에 보관하고 직사광선을 피할 것."
)
VOLUME = re.compile(r"(?<!\d)(\d+(?:\.\d+)?)\s*(ml|mL|ML|g|G|매|개|입|쌍)(?![A-Za-z])")


def stable_number(value):
    return int.from_bytes(hashlib.sha256(str(value).encode("utf-8")).digest()[:8], "big")


def profile_for(category_id, name):
    """Use the product type, not just the broad department, for ingredient selection."""
    root = category_id // 100
    if root == 6:
        return "tool"
    if root == 8:
        return "tool" if category_id == 803 else "nail"
    if root == 11:
        return "fragrance"
    if root == 5:
        return {501: "lip", 502: "base", 503: "eye"}.get(category_id, "base")
    if root == 9:
        if category_id == 905:
            return "tool"
        if category_id in (902, 907):
            return "hair_conditioner"
        if category_id in (903, 904, 906):
            return "hair_oil"
        return "hair"
    if root == 10:
        if category_id == 1001:
            return "body_wash"
        if category_id == 1007:
            return "deodorant"
        return "body"
    if root == 4 or category_id == 704:
        return "sun"
    if root == 2 or category_id == 705:
        return "mask"
    if root == 3 or category_id == 703:
        if category_id == 307:
            return "tool"
        return "cleansing_oil" if category_id == 302 else "cleanser"
    if root == 7:
        return "body" if category_id == 702 else "cream"
    if category_id == 107:
        return "tool"
    if category_id == 103 or "크림" in name:
        return "cream"
    if category_id == 102:
        return "serum"
    if category_id == 104:
        return "cream"
    return "toner"


def ingredients_for(profile, product_id):
    if profile == "tool":
        return "해당 없음 (화장품이 아닌 뷰티소품)"
    if profile == "nail":
        ingredients = NAIL_INGREDIENTS
    elif profile == "cleansing_oil":
        ingredients = CLEANSING_OIL_INGREDIENTS
    elif profile == "hair_oil":
        ingredients = HAIR_OIL_INGREDIENTS
    elif profile == "fragrance":
        ingredients = FRAGRANCE_INGREDIENTS
    elif profile in MAKEUP_PROFILES:
        ingredients = MAKEUP_BASE + MAKEUP_PROFILES[profile]
    else:
        ingredients = SKIN_BASE + SKIN_PROFILES[profile]
    # Stable per-product variation while retaining the category's key ingredients.
    extras = ("소듐시트레이트", "하이드록시에틸셀룰로오스", "폴리솔베이트20", "피이지-40하이드로제네이티드캐스터오일")
    selected = [extras[(stable_number(product_id) + offset) % len(extras)] for offset in range(2)]
    return ", ".join(dict.fromkeys((*ingredients, *selected)))


def volume_for(name, profile):
    match = VOLUME.search(name)
    if match:
        unit = match.group(2).lower()
        return f"본품 {match.group(1)}{unit}"
    return "본품 1개" if profile == "tool" else "본품 1개입"


def disclosure_for(row):
    product_id, category_id, brand, name = row
    profile = profile_for(category_id, name)
    brand_hash = stable_number(brand)
    manufacturer = MANUFACTURERS[(brand_hash + product_id % 2) % len(MANUFACTURERS)]
    responsible_seller = f"(주){brand}뷰티"
    phone_number = 1000 + brand_hash % 9000
    phone_suffix = 1000 + (brand_hash // 9000) % 9000
    directions = {
        "toner": "세안 후 적당량을 덜어 피부 결을 따라 부드럽게 펴 바릅니다.",
        "serum": "토너 사용 후 적당량을 덜어 피부에 고르게 펴 바르고 가볍게 두드려 흡수시킵니다.",
        "cream": "스킨케어 마지막 단계에서 적당량을 덜어 피부에 고르게 펴 바릅니다.",
        "mask": "세안 후 피부에 밀착시켜 사용하고, 남은 내용물은 가볍게 두드려 흡수시킵니다.",
        "cleanser": "적당량을 덜어 피부에 부드럽게 마사지한 뒤 미온수로 충분히 씻어냅니다.",
        "sun": "외출 전 피부에 적당량을 고르게 펴 바릅니다.",
        "lip": "입술 안쪽부터 바깥쪽으로 부드럽게 펴 바릅니다.",
        "eye": "눈가에 적당량을 덜어 원하는 부위에 부드럽게 바릅니다.",
        "base": "기초 화장 후 얼굴에 적당량을 얇고 고르게 펴 바릅니다.",
        "nail": "손톱 표면을 정돈한 후 얇게 바르고 충분히 건조합니다.",
        "hair": "모발 또는 두피에 적당량을 사용하고 제품 유형에 따라 씻어냅니다.",
        "hair_conditioner": "샴푸 후 젖은 모발에 골고루 바르고 잠시 뒤 미온수로 씻어냅니다.",
        "hair_oil": "모발 끝부분에 적당량을 덜어 고르게 발라줍니다.",
        "body": "깨끗한 피부에 적당량을 덜어 부드럽게 펴 바릅니다.",
        "body_wash": "적당량을 거품 내어 몸에 마사지한 뒤 미온수로 씻어냅니다.",
        "deodorant": "깨끗하고 건조한 피부에 적당량을 고르게 바릅니다.",
        "cleansing_oil": "마른 손에 적당량을 덜어 얼굴에 마사지한 뒤 물을 더해 유화시키고 씻어냅니다.",
        "fragrance": "적당량을 손목이나 목 주변에 분사합니다.",
        "tool": "사용 부위에 맞게 사용하고 사용 후 청결하게 보관합니다.",
    }
    return {
        "product_id": product_id,
        "volume_or_weight": volume_for(name, profile),
        "product_specification": "뷰티소품" if profile == "tool" else "모든 피부 타입",
        "shelf_life": "해당 없음" if profile == "tool" else "제조일로부터 36개월 / 개봉 후 12개월",
        "directions": directions[profile],
        "manufacturer": manufacturer,
        "responsible_seller": responsible_seller,
        "customized_seller": "해당 없음",
        "country_of_origin": "대한민국",
        "ingredients": ingredients_for(profile, product_id),
        "functional_cosmetic_status": "자외선 차단 기능성 화장품 심사필" if profile == "sun" else "해당 없음",
        "precautions": "사용 전 제품 상태를 확인하고 어린이의 손이 닿지 않는 곳에 보관할 것." if profile == "tool" else PRECAUTIONS,
        "quality_guarantee": QUALITY,
        "customer_service_phone": f"070-{phone_number:04d}-{phone_suffix:04d}",
    }


INSERT = text("""
    INSERT INTO product_disclosures (
        product_id, volume_or_weight, product_specification, shelf_life, directions,
        manufacturer, responsible_seller, customized_seller, country_of_origin,
        ingredients, functional_cosmetic_status, precautions, quality_guarantee,
        customer_service_phone
    ) VALUES (
        :product_id, :volume_or_weight, :product_specification, :shelf_life, :directions,
        :manufacturer, :responsible_seller, :customized_seller, :country_of_origin,
        :ingredients, :functional_cosmetic_status, :precautions, :quality_guarantee,
        :customer_service_phone
    ) ON DUPLICATE KEY UPDATE product_id = product_id
""")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Create the table and fill missing products")
    args = parser.parse_args()
    engine = get_engine()
    with engine.connect() as connection:
        rows = connection.execute(text("""
            SELECT product_id, category_id, brand_name, product_name
            FROM products ORDER BY product_id
        """)).all()
    disclosures = [disclosure_for(tuple(row)) for row in rows]
    print(f"Products: {len(disclosures)}; first IDs: {[item['product_id'] for item in disclosures[:5]]}")
    if not args.apply:
        print("Preview only; use --apply to create and populate product_disclosures.")
        return
    ddl = Path(__file__).resolve().parents[1] / "sql/modules/product_disclosures.sql"
    with engine.begin() as connection:
        connection.execute(text(ddl.read_text(encoding="utf-8")))
        for start in range(0, len(disclosures), 200):
            connection.execute(INSERT, disclosures[start:start + 200])
        total = connection.scalar(text("SELECT COUNT(*) FROM product_disclosures"))
        missing = connection.scalar(text("""
            SELECT COUNT(*) FROM products p
            LEFT JOIN product_disclosures d USING (product_id)
            WHERE d.product_id IS NULL
        """))
    print(f"Disclosures: {total}; products without disclosure: {missing}")


if __name__ == "__main__":
    main()
