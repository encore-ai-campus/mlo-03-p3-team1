#!/usr/bin/env python3
"""바꾼 파일이 영향을 주는 백엔드 서비스를 import 관계로 계산한다.

사용법 (저장소 어디서나):
    python3 infra/jenkins/backend/affected_services.py --base origin/main   # 이 브랜치에서 바꾼 파일
    python3 infra/jenkins/backend/affected_services.py backend/common/stock/ledger.py

공통 코드(backend/common)를 바꾸면 그 코드를 직접 쓰는 서비스뿐 아니라, 다른 공통 코드를 거쳐 쓰는 서비스도
함께 배포해야 한다. 각 서비스의 시작 파일에서 import를 끝까지 따라가 확인한다.
함수 안에서 하는 import도 포함한다. 문자열로 하는 동적 import는 찾지 못한다.
"""
import argparse
import ast
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
# 이름: (시작 파일, 화면에 보여 줄 설명)
SERVICES = {
    "backend": ("app/main.py", "통합 앱 8000"),
    "search": ("services/search/main.py", "검색 8001"),
    "user": ("services/user/main.py", "사용자 8002"),
    "product": ("services/product/main.py", "상품 8003"),
    "order": ("services/order/main.py", "주문 8004"),
    "inventory": ("services/inventory/main.py", "재고 8005"),
    "analytics": ("services/analytics/main.py", "분석 (포트 미정)"),
    "shipment_worker": ("services/inventory/shipment_worker.py", "출고 자동 작업자 (재고 서비스 배포 후 직접 재시작)"),
    "consumer": ("app/consumers/kafka_to_mongo.py", "Kafka 컨슈머 (배포 후 직접 재시작)"),
}
# 배포 파일에 없거나 실행 중인 서비스가 쓰지 않는 파일
IGNORED_PARTS = {"tests", "scripts", "sql", "__pycache__"}


def module_files(root, dotted):
    """a.b.c 를 import할 때 실행되는 파일: 상위 패키지의 __init__.py 와 모듈.

    from a.b import c 의 c 는 함수나 값일 수도 있으므로 a/b.py 처럼 중간 이름의 모듈도 찾는다.
    """
    parts = dotted.split(".")
    found = []
    for size in range(1, len(parts) + 1):
        path = root.joinpath(*parts[:size])
        found += [path / "__init__.py", path.with_name(path.name + ".py")]
    return [path for path in found if path.is_file()]


def imported_files(root, path):
    package = path.relative_to(root).parent.parts
    files = []
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            for name in node.names:
                files += module_files(root, name.name)
        elif isinstance(node, ast.ImportFrom):
            base = list(package[: len(package) - node.level + 1]) if node.level else []
            base += node.module.split(".") if node.module else []
            for name in node.names:
                files += module_files(root, ".".join([*base, name.name]))
    return files


def closure(root, entry):
    """시작 파일에서 import로 이어지는 모든 파일 (backend 기준 경로)"""
    dotted = ".".join(Path(entry).with_suffix("").parts)
    todo = module_files(root, dotted)
    seen = set()
    while todo:
        path = todo.pop()
        if path not in seen:
            seen.add(path)
            todo += imported_files(root, path)
    return {path.relative_to(root).as_posix() for path in seen}


def affected(root, changed):
    """changed(저장소 기준 경로)가 영향을 주는 서비스 이름. SERVICES 순서로 돌려준다."""
    closures = {name: closure(root, entry) for name, (entry, _) in SERVICES.items()
                if (root / entry).is_file()}
    used = set().union(*closures.values())
    result = set()
    for item in changed:
        parts = Path(item).parts
        if len(parts) < 2 or parts[0] != "backend" or IGNORED_PARTS & set(parts):
            continue
        file = "/".join(parts[1:])
        if file in used:
            result |= {name for name, files in closures.items() if file in files}
        elif file == "requirements.txt":
            result |= set(closures) - {"consumer"}
        elif file == "requirements-consumer.txt":
            result.add("consumer")
        elif parts[1] == "common":
            # 지워졌거나 코드가 아닌 공통 파일은 누가 썼는지 알 수 없어 모두로 본다.
            result |= set(closures)
        elif parts[1] == "services" and len(parts) > 3:
            result |= {parts[2], "backend"} & set(closures)
        elif parts[1] == "app":
            result.add("backend")
    return [name for name in SERVICES if name in result]


def changed_since(base):
    output = subprocess.run(
        ["git", "-C", str(REPO), "diff", "--name-only", "--no-renames", "-z", f"{base}...HEAD"],
        check=True, stdout=subprocess.PIPE).stdout
    return [name for name in output.decode("utf-8").split("\0") if name]


def main():
    parser = argparse.ArgumentParser(description="바꾼 파일이 영향을 주는 백엔드 서비스 계산")
    parser.add_argument("files", nargs="*", help="저장소 기준 경로")
    parser.add_argument("--base", help="이 커밋이나 브랜치에서 갈라진 뒤 바꾼 파일을 사용")
    args = parser.parse_args()
    if bool(args.files) == bool(args.base):
        parser.error("파일 목록이나 --base 중 하나를 지정하세요.")
    names = affected(REPO / "backend", args.files or changed_since(args.base))
    if not names:
        print("영향받는 백엔드 서비스가 없습니다.")
        return
    print("영향받는 서비스: " + ", ".join(f"{name}({SERVICES[name][1]})" for name in names))


if __name__ == "__main__":
    sys.exit(main())
