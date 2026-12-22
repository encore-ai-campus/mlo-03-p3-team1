import json
from pathlib import Path


def main():
    root = Path(__file__).resolve().parents[2]
    network_path = root / "frontend/shop/src/data/store_locations.json"
    output_path = root / "backend/app/services/user/store_search.json"
    regions = {2: "강원", 3: "전라", 4: "경상", 5: "충청", 6: "제주"}
    entries = []
    for area, code, name, *_ in json.loads(network_path.read_text(encoding="utf-8"))["places"]:
        if not code.startswith("ST-"):
            continue
        if area != 1:
            region = regions[area]
        elif name.startswith("서울 ") or code == "ST-01":
            region = "서울"
        else:
            region = "인천" if name.startswith("인천 ") else "경기"
        city = name.split()[0] + "시" if region == "경기" else ""
        entries.append((code, name, region, city))
    entries.sort(key=lambda entry: int(entry[0][3:]))
    output_path.write_text(
        "[\n" + ",\n".join(json.dumps(row, ensure_ascii=False) for row in entries) + "\n]\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
