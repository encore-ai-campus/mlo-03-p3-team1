# 서비스끼리, 그리고 공통 코드가 서비스나 app을 import하지 않는지 검사합니다.
# 서비스는 common/과 DB 테이블로만 연결됩니다.
import ast
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parents[1]

MODULE_FILES = {
    "logistics_network": [
        "services/inventory/api/logistics_network.py",
        "services/inventory/schemas/logistics_network.py",
        "services/inventory/services/logistics_network_service.py",
        "services/inventory/repositories/logistics_network_repository.py",
    ],
    "analytics": [
        "services/analytics/api/admin.py",
        "services/analytics/schemas/admin.py",
        "services/analytics/services/analytics_service.py",
        "services/analytics/services/analytics_calculator.py",
        "services/analytics/repositories/analytics_repository.py",
    ],
}


def imported_names(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            names.append(module)
            names.extend(f"{module}.{alias.name}" for alias in node.names)
    return names


@pytest.mark.parametrize(
    ("owner", "other"),
    [("logistics_network", "analytics"), ("analytics", "logistics_network")],
)
def test_modules_do_not_import_each_other(owner, other):
    for relative_path in MODULE_FILES[owner]:
        path = BACKEND_DIR / relative_path
        assert path.exists(), f"{relative_path} 파일이 없습니다."
        violations = [name for name in imported_names(path) if other in name]
        assert not violations, f"{relative_path}가 {other} 모듈을 import합니다: {violations}"


def imported_modules(relative_path: str, source: str) -> list[str]:
    # 상대 import를 절대 모듈 경로로 바꾸고, "from 패키지 import 이름"은 "패키지.이름"으로 펼친다.
    package = list(Path(relative_path).with_suffix("").parts[:-1])
    names = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            names.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            base = package[:len(package) - node.level + 1] if node.level else []
            module = ".".join(base + ([node.module] if node.module else []))
            names.extend(f"{module}.{alias.name}" for alias in node.names)
    return names


def violations(relative_path: str, modules: list[str]) -> list[str]:
    # common은 services·app을, 서비스는 다른 서비스와 app을 import할 수 없다.
    owner, *rest = Path(relative_path).parts
    found = []
    for module in modules:
        target, *names = module.split(".")
        if owner == "common" and target in ("services", "app"):
            found.append(module)
        elif owner == "services" and target == "services" and names[:1] != rest[:1]:
            found.append(module)
        elif owner == "services" and target == "app":
            found.append(module)
    return found


def has_import(source: str) -> bool:
    return any(isinstance(node, (ast.Import, ast.ImportFrom)) for node in ast.walk(ast.parse(source)))


@pytest.mark.parametrize("source, expected", [
    ("# 상품 서비스", False),
    ("from .router import router", True),
    ("import fastapi", True),
])
def test_import_in_package_init_is_detected(source, expected):
    assert has_import(source) is expected


def test_package_init_files_have_no_imports():
    # Kafka 컨슈머 환경에는 FastAPI·SQLAlchemy가 없어, 패키지 초기화 파일에서 import하면 컨슈머가 시작되지 않는다.
    paths = [path for folder in ("app", "common", "services") for path in (BACKEND_DIR / folder).rglob("__init__.py")]
    assert paths, "검사할 파일이 없습니다."
    errors = [path.relative_to(BACKEND_DIR).as_posix() for path in paths if has_import(path.read_text(encoding="utf-8"))]
    assert not errors, "__init__.py에는 import를 넣지 않습니다: " + ", ".join(errors)


def test_relative_import_is_resolved():
    source = "from ...order.repositories import order_repository"
    assert "services.order.repositories.order_repository" in imported_modules("services/user/services/a.py", source)


@pytest.mark.parametrize("path, module, allowed", [
    ("services/user/services/a.py", "services.order.repositories", False),
    ("services/user/services/a.py", "services.user.repositories", True),
    ("services/user/services/a.py", "common.stock.ledger", True),
    ("services/user/services/a.py", "app.repositories", False),
    ("services/user/router.py", "app.main", False),
    ("common/stock/ledger.py", "services.order", False),
    ("common/stock/ledger.py", "app.main", False),
])
def test_import_rules(path, module, allowed):
    assert (violations(path, [module]) == []) is allowed


def test_source_files_follow_import_rules():
    errors, checked = [], 0
    for folder in ("common", "services"):
        for path in sorted((BACKEND_DIR / folder).rglob("*.py")):
            relative_path = path.relative_to(BACKEND_DIR).as_posix()
            if "/tests/" in relative_path:
                continue  # 테스트는 app.main과 scripts를 불러올 수 있다.
            checked += 1
            found = violations(relative_path, imported_modules(relative_path, path.read_text(encoding="utf-8")))
            errors.extend(f"{relative_path} → {module}" for module in found)
    assert checked, "검사할 파일이 없습니다."
    assert not errors, "금지된 import가 있습니다:\n" + "\n".join(errors)
