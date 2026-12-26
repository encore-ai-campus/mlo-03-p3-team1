"""affected_services.py 테스트. 작은 예시 코드로 계산 규칙을, 실제 코드로 배포에 중요한 관계를 확인한다."""
import importlib.util
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "affected_services.py"
spec = importlib.util.spec_from_file_location("affected_services", SCRIPT)
tool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tool)

FILES = {
    "app/main.py": "from services.order.router import router\nfrom services.search.router import router as s\n",
    "services/order/main.py": "from .router import router\n",
    "services/order/router.py": "from common.stock.ledger import change\nrouter = 1\n",
    "services/search/main.py": "from services.search.router import router\n",
    "services/search/router.py": "def f():\n    from common.stock import queries\nrouter = 1\n",
    "services/user/main.py": "import common.enums\n",
    "common/__init__.py": "",
    "common/enums.py": "",
    "common/stock/__init__.py": "",
    "common/stock/ledger.py": "change = 1\n",
    "common/stock/queries.py": "from .ledger import change\nfrom ..core import text\n",
    "common/core/text.py": "",
}


class RuleTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for name, text in FILES.items():
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")

    def check(self, changed, expected):
        self.assertEqual(tool.affected(self.root, changed), expected)

    def test_direct_and_indirect_imports(self):
        # 검색은 queries 를 거쳐 ledger 를 쓴다.
        self.check(["backend/common/stock/ledger.py"], ["backend", "search", "order"])
        self.check(["backend/common/stock/queries.py"], ["backend", "search"])
        self.check(["backend/common/core/text.py"], ["backend", "search"])
        self.check(["backend/common/stock/__init__.py"], ["backend", "search", "order"])
        self.check(["backend/common/enums.py"], ["user"])

    def test_service_files(self):
        self.check(["backend/services/order/router.py"], ["backend", "order"])
        self.check(["backend/services/order/main.py"], ["order"])
        self.check(["backend/app/main.py"], ["backend"])

    def test_unknown_files_are_not_missed(self):
        # 지운 파일은 누가 썼는지 알 수 없으므로 넓게 잡는다.
        self.check(["backend/common/removed.py"], ["backend", "search", "user", "order"])
        self.check(["backend/services/order/removed.py"], ["backend", "order"])
        self.check(["backend/requirements.txt"], ["backend", "search", "user", "order"])

    def test_ignores_files_not_deployed(self):
        self.check(["backend/tests/test_x.py", "backend/services/order/tests/test_y.py", "backend/scripts/seed.py",
                    "frontend/shop/src/main.js", "README.md", "backend/AGENTS.md"], [])


class RealCodeTest(unittest.TestCase):
    def test_all_entry_files_exist(self):
        for name, (entry, _) in tool.SERVICES.items():
            self.assertTrue((tool.REPO / "backend" / entry).is_file(), name)

    def test_stock_ledger_reaches_services_that_show_or_change_stock(self):
        names = tool.affected(tool.REPO / "backend", ["backend/common/stock/ledger.py"])
        self.assertLessEqual({"backend", "search", "product", "order", "inventory"}, set(names))
        self.assertNotIn("consumer", names)

    def test_unified_app_includes_every_service(self):
        root = tool.REPO / "backend"
        unified = tool.closure(root, tool.SERVICES["backend"][0])
        for name, (entry, _) in tool.SERVICES.items():
            if entry.startswith("services/"):
                self.assertLessEqual(tool.closure(root, entry) - {entry}, unified, name)


if __name__ == "__main__":
    unittest.main()
