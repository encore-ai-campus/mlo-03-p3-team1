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


def pr(*labels, number=32, merged=True, branch="main"):
    return dict(number=number, merged_at=merged, base=dict(ref=branch),
                labels=[dict(name=name) for name in labels])


class LabelTest(unittest.TestCase):
    def test_single(self):
        self.assertEqual(select([pr(FRONT, BLUE)]), "blue|#32")
        self.assertEqual(select([pr(FRONT, GREEN)]), "green|#32")

    def test_both(self):
        self.assertEqual(select([pr(FRONT, GREEN, BLUE)]), "blue,green|#32")

    def test_skip(self):
        for item in [pr(), pr(FRONT), pr(GREEN), pr("⚙️ Backend", BLUE),
                     pr(FRONT, GREEN, merged=False), pr(FRONT, GREEN, branch="dev")]:
            self.assertEqual(select([item]), "skip")

    def test_separate_prs(self):
        self.assertEqual(select([pr(FRONT), pr(BLUE, number=33)]), "skip")
        self.assertEqual(select([pr(FRONT, GREEN), pr("⚙️ Backend", BLUE, number=33)]),
                         "green|#32")


if __name__ == "__main__":
    unittest.main()
