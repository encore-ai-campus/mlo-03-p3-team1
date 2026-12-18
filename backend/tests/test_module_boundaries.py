# 기능 A(물류 네트워크)와 기능 B(데이터 분석)가 서로의 코드를 import하지 않는지 검사합니다.
# 두 기능은 공통 계층(core, common, database)과 DB 테이블로만 연결됩니다.
import ast
from pathlib import Path

import pytest

APP_DIR = Path(__file__).resolve().parents[1] / "app"

MODULE_FILES = {
    "logistics_network": [
        "api/admin/logistics_network.py",
        "schemas/admin/logistics_network.py",
        "services/admin/logistics_network_service.py",
        "repositories/logistics_network_repository.py",
    ],
    "analytics": [
        "api/admin/analytics.py",
        "schemas/admin/analytics.py",
        "services/admin/analytics_service.py",
        "services/admin/analytics_calculator.py",
        "repositories/analytics_repository.py",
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
        path = APP_DIR / relative_path
        assert path.exists(), f"{relative_path} 파일이 없습니다."
        violations = [name for name in imported_names(path) if other in name]
        assert not violations, f"{relative_path}가 {other} 모듈을 import합니다: {violations}"
