"""Run with python3 test_labels.py. No network or SSH access required."""
from pathlib import Path
import unittest

source = Path(__file__).with_name("Jenkinsfile").read_text(encoding="utf-8")
scope = {}
exec("def select(prs):" + source.split("def select(prs):", 1)[1].split("prs=[]", 1)[0], scope)
select = scope["select"]
FRONT = "🖥️ Frontend"
BLUE = "🔵 Blue"
GREEN = "🟢 Green"
SHOP = "🛍️ Shop"
ADMIN = "🛠️ Admin"
WAREHOUSE = "🏭 Warehouse"


def pr(*labels, number=32, merged=True, branch="main"):
    return dict(number=number, merged_at=merged, base=dict(ref=branch),
                labels=[dict(name=name) for name in labels])


class LabelTest(unittest.TestCase):
    def test_legacy_without_app_labels(self):
        # 앱 라벨이 없으면 예전처럼 쇼핑몰과 관리자를 함께 배포한다.
        self.assertEqual(select([pr(FRONT, BLUE)]), "blue|admin|nowarehouse|#32")
        self.assertEqual(select([pr(FRONT, GREEN)]), "green|admin|nowarehouse|#32")
        self.assertEqual(select([pr(FRONT, GREEN, BLUE)]), "blue,green|admin|nowarehouse|#32")

    def test_shop_only(self):
        self.assertEqual(select([pr(FRONT, SHOP, BLUE)]), "blue|noadmin|nowarehouse|#32")
        self.assertEqual(select([pr(FRONT, SHOP, BLUE, GREEN)]), "blue,green|noadmin|nowarehouse|#32")

    def test_admin_only(self):
        # 관리자는 두 서버에 함께 배포하므로 색상 라벨이 없어도 된다.
        self.assertEqual(select([pr(FRONT, ADMIN)]), "none|admin|nowarehouse|#32")
        self.assertEqual(select([pr(FRONT, ADMIN, BLUE)]), "none|admin|nowarehouse|#32")

    def test_shop_and_admin(self):
        self.assertEqual(select([pr(FRONT, SHOP, ADMIN, GREEN)]), "green|admin|nowarehouse|#32")
        self.assertEqual(select([pr(FRONT, SHOP, ADMIN)]), "none|admin|nowarehouse|#32")

    def test_warehouse(self):
        # 가상 물류센터도 관리자처럼 두 서버에 함께 배포하므로 색상 라벨을 보지 않는다.
        self.assertEqual(select([pr(FRONT, WAREHOUSE)]), "none|noadmin|warehouse|#32")
        self.assertEqual(select([pr(FRONT, WAREHOUSE, BLUE)]), "none|noadmin|warehouse|#32")
        self.assertEqual(select([pr(FRONT, WAREHOUSE, ADMIN)]), "none|admin|warehouse|#32")
        self.assertEqual(select([pr(FRONT, WAREHOUSE, SHOP, BLUE)]), "blue|noadmin|warehouse|#32")
        self.assertEqual(select([pr(FRONT, GREEN), pr(FRONT, WAREHOUSE, number=33)]),
                         "green|admin|warehouse|#32,#33")

    def test_skip(self):
        for item in [pr(), pr(FRONT), pr(GREEN), pr("⚙️ Backend", BLUE),
                     pr(FRONT, SHOP), pr(SHOP, BLUE), pr(ADMIN), pr(ADMIN, BLUE),
                     pr(WAREHOUSE), pr(WAREHOUSE, BLUE), pr(FRONT, WAREHOUSE, merged=False),
                     pr(FRONT, GREEN, merged=False), pr(FRONT, GREEN, branch="dev"),
                     pr(FRONT, ADMIN, merged=False)]:
            self.assertEqual(select([item]), "skip")

    def test_separate_prs(self):
        self.assertEqual(select([pr(FRONT), pr(BLUE, number=33)]), "skip")
        self.assertEqual(select([pr(FRONT, GREEN), pr("⚙️ Backend", BLUE, number=33)]),
                         "green|admin|nowarehouse|#32")
        self.assertEqual(select([pr(FRONT, SHOP, BLUE), pr(FRONT, ADMIN, number=33)]),
                         "blue|admin|nowarehouse|#32,#33")
        self.assertEqual(select([pr(FRONT, SHOP), pr(FRONT, ADMIN, BLUE, number=33)]),
                         "none|admin|nowarehouse|#33")


if __name__ == "__main__":
    unittest.main()
