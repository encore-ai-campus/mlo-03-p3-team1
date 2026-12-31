"""미배포 계산 테스트. 네트워크와 서버에 접속하지 않는다."""
import importlib.util
import itertools
import json
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("deploy_plan", HERE / "plan.py")
plan = importlib.util.module_from_spec(spec)
spec.loader.exec_module(plan)

FRONT, SHOP, ADMIN, WAREHOUSE = "🖥️ Frontend", "🛍️ Shop", "🛠️ Admin", "🏭 Warehouse"
BACKEND, ORDER, INVENTORY, BLUE, GREEN = "⚙️ Backend", "🧾 Order", "🗃️ Inventory", "🔵 Blue", "🟢 Green"
BOTH = {"blue", "green"}


def sha(n):
    return "%040x" % n


def pr(number, *labels):
    return {"number": number, "labels": list(labels)}


def history_of(size):
    """커밋 1..size 가 차례로 머지된 main. 반환 함수는 (이전, 이후] 커밋이다."""
    def between(rev, target=sha(size)):
        return [sha(n) for n in range(int(target, 16), int(rev, 16), -1)]
    return between


class LabelTest(unittest.TestCase):
    def test_frontend_matches_current_pipeline(self):
        source = (HERE.parent / "frontend" / "Jenkinsfile").read_text(encoding="utf-8")
        scope = {}
        exec("def select(prs):" + source.split("def select(prs):", 1)[1].split("prs=[]", 1)[0], scope)
        names = [FRONT, SHOP, ADMIN, WAREHOUSE, BLUE, GREEN, BACKEND]
        for picked in itertools.product([False, True], repeat=len(names)):
            labels = [n for n, use in zip(names, picked) if use]
            old = scope["select"]([{"number": 1, "merged_at": "x", "base": {"ref": "main"},
                                    "labels": [{"name": n} for n in labels]}])
            shop, admin, warehouse = (plan.wanted(app, labels)[0] for app in ("shop", "admin", "warehouse"))
            new = "skip"
            if shop or admin or warehouse:
                new = "|".join([",".join(sorted(shop)) or "none", "admin" if admin else "noadmin",
                                "warehouse" if warehouse else "nowarehouse", "#1"])
            self.assertEqual(new, old, labels)

    def test_backend_matches_current_pipeline(self):
        source = (HERE.parent / "backend" / "Jenkinsfile").read_text(encoding="utf-8")
        services = dict(re.findall(r"^    (\w+)\s*: \[label: '(\w+)'", source, re.M))
        backend_apps = {a: v["label"] for a, v in plan.APPS.items() if "port" in v}
        self.assertEqual(backend_apps, services)
        ports = dict(re.findall(r"^    (\w+)\s*: \[label: .*?port: '(\d+)'", source, re.M))
        self.assertEqual({a: str(v["port"]) for a, v in plan.APPS.items() if "port" in v}, ports)
        names = [BACKEND, "🔎 Search", "👤 User", "🏷️ Product", ORDER, INVENTORY, BLUE, GREEN, FRONT]
        for picked in itertools.product([False, True], repeat=len(names)):
            labels = [n for n, use in zip(names, picked) if use]
            text = " ".join(labels).lower()
            for app, label in services.items():
                match = re.search(r"\b%s\b" % label, text)
                colors = {c for c in BOTH if match and re.search(r"\b%s\b" % c, text)}
                self.assertEqual(plan.wanted(app, labels), (colors, bool(match and not colors)), (app, labels))


class PendingTest(unittest.TestCase):
    def pending(self, app, blue, green, prs, size=10):
        return plan.pending(app, {"blue": sha(blue), "green": sha(green)}, history_of(size),
                            {sha(n): item for n, item in prs.items()})

    def test_deployed_pr_is_not_repeated(self):
        # #289: 서버에 올라갔지만 뒷단계가 실패해 옛 방식은 계속 다시 배포했다.
        prs = {5: pr(289, INVENTORY, BLUE, GREEN), 6: pr(293, INVENTORY)}
        result = self.pending("inventory", 5, 5, prs)
        self.assertEqual(result["colors"], [])
        self.assertEqual(result["prs"], [])
        self.assertEqual(result["no_color"], [293])

    def test_color_label_added_later_is_found(self):
        prs = {3: pr(30, ORDER), 9: pr(90, FRONT)}
        self.assertEqual(self.pending("order", 2, 2, prs)["no_color"], [30])
        prs[3] = pr(30, ORDER, BLUE, GREEN)
        result = self.pending("order", 2, 2, prs)
        self.assertEqual((result["colors"], result["prs"], result["no_color"]), (["blue", "green"], [30], []))

    def test_each_color_uses_its_own_server(self):
        prs = {5: pr(50, FRONT, SHOP, GREEN), 7: pr(70, FRONT, SHOP, BLUE, GREEN)}
        self.assertEqual(self.pending("shop", 4, 5, {5: prs[5]})["colors"], [])
        self.assertEqual(self.pending("shop", 7, 4, {5: prs[5]})["colors"], ["green"])
        result = self.pending("shop", 7, 5, prs)
        self.assertEqual((result["colors"], result["prs"]), (["green"], [70]))

    def test_both_server_apps_follow_the_older_server(self):
        result = self.pending("admin", 9, 3, {5: pr(50, FRONT, ADMIN)})
        self.assertEqual((result["colors"], result["prs"]), (["blue", "green"], [50]))
        self.assertEqual(self.pending("admin", 9, 5, {5: pr(50, FRONT, ADMIN)})["colors"], [])

    def test_far_behind_app_has_no_limit(self):
        result = self.pending("warehouse", 1, 1, {2: pr(20, FRONT, WAREHOUSE)}, size=200)
        self.assertEqual(result["prs"], [20])

    def test_commits_without_pr_are_counted(self):
        self.assertEqual(self.pending("order", 8, 8, {10: pr(1, FRONT)})["without_pr"], 1)

    def test_newer_server_is_not_pending(self):
        self.assertEqual(self.pending("order", 12, 12, {})["colors"], [])


class ReadVersionTest(unittest.TestCase):
    def fetch(self, change=None):
        def call(url, headers=None):
            host = (headers or {}).get("Host", "")
            if change and change(url, host) is not None:
                return change(url, host)
            if url.endswith("/health"):
                return json.dumps({"status": "ok", "revision": sha(1)})
            if url.endswith("/warehouse/"):
                return "<html></html><!-- omni-warehouse %s-3 -->" % sha(4)
            return "<html></html><!-- %s %s-2 -->" % ("omni-admin" if host.startswith("admin") else "omni",
                                                     sha(3 if host.startswith("admin") else 2))
        return call

    def test_reads_every_app_on_both_servers(self):
        versions = plan.read_versions(self.fetch())
        self.assertEqual(set(versions), set(plan.APPS))
        self.assertEqual(versions["search"], {"blue": sha(1), "green": sha(1)})
        self.assertEqual([versions[a]["green"] for a in ("shop", "admin", "warehouse")], [sha(2), sha(3), sha(4)])

    def test_missing_or_conflicting_version_fails(self):
        for body in ("{}", "[]", '{"revision": "unknown"}', "not json"):
            with self.assertRaises(plan.PlanError):
                plan.read_versions(self.fetch(lambda u, h: body if ":8004/" in u else None))
        # 물류센터 경로가 없으면 관리자 HTML이 200으로 온다.
        for body in ("<!-- omni-admin %s-1 -->" % sha(3),
                     "<!-- omni-warehouse %s-1 --><!-- omni-warehouse %s-1 -->" % (sha(1), sha(2))):
            with self.assertRaises(plan.PlanError):
                plan.read_versions(self.fetch(lambda u, h: body if u.endswith("/warehouse/") else None))

    def test_retries_then_fails(self):
        calls = []

        def broken():
            calls.append(1)
            raise OSError("끊김")
        with self.assertRaises(plan.PlanError):
            plan.retry(broken, "주문", delay=0)
        self.assertEqual(len(calls), 3)
        results = iter([OSError("끊김"), "ok"])

        def flaky():
            value = next(results)
            if isinstance(value, Exception):
                raise value
            return value
        self.assertEqual(plan.retry(flaky, "주문", delay=0), "ok")


class LoadPrTest(unittest.TestCase):
    def api(self, pages, by_commit=None):
        self.urls = []

        def call(url):
            self.urls.append(url)
            if "/commits/" in url:
                return (by_commit or {}).get(url.split("/commits/")[1].split("/")[0], [])
            number = int(re.search(r"[?&]page=(\d+)", url).group(1))
            return pages[number - 1] if number <= len(pages) else []
        return call

    def item(self, number, commit, merged="x", base="main"):
        return {"number": number, "merged_at": merged, "merge_commit_sha": commit, "base": {"ref": base},
                "labels": [{"name": ORDER}]}

    def test_reads_pages_until_every_commit_is_found(self):
        first = [self.item(500 - n, sha(1000 + n)) for n in range(100)]
        pages = [first, [self.item(3, sha(3))], [self.item(1, sha(1))]]
        found = plan.load_prs({sha(1000): "", sha(3): ""}, self.api(pages))
        self.assertEqual((found[sha(3)]["number"], found[sha(3)]["labels"]), (3, [ORDER]))
        self.assertEqual(len(self.urls), 2)

    def test_unmerged_and_other_branches_are_ignored(self):
        pages = [[self.item(1, sha(1), merged=None), self.item(2, sha(2), base="dev")]]
        self.assertEqual(plan.load_prs({sha(1): "", sha(2): ""}, self.api(pages)), {})

    def test_fresh_merge_is_looked_up_by_commit(self):
        found = plan.load_prs({sha(9): "Merge pull request #9 from a/b"},
                              self.api([[]], {sha(9): [self.item(9, sha(9))]}))
        self.assertEqual(found[sha(9)]["number"], 9)

    def test_merge_commit_without_pr_fails(self):
        with self.assertRaises(plan.PlanError):
            plan.load_prs({sha(9): "Merge pull request #9 from a/b"}, self.api([[]]))

    def test_no_commits_needs_no_api(self):
        self.assertEqual(plan.load_prs({}, self.api([])), {})
        self.assertEqual(self.urls, [])


class GitTest(unittest.TestCase):
    def test_commits_between(self):
        with tempfile.TemporaryDirectory() as folder:
            def git(*args):
                return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-C", folder, *args],
                                      check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE).stdout.decode().strip()
            git("init", "-q")
            shas = []
            for n in range(3):
                git("commit", "-q", "--allow-empty", "-m", "커밋 %d" % n)
                shas.append(git("rev-parse", "HEAD"))
            git("checkout", "-q", "--orphan", "other")
            git("commit", "-q", "--allow-empty", "-m", "other")
            other = git("rev-parse", "HEAD")
            self.assertEqual(plan.commits_between(shas[0], shas[2], folder), {shas[2]: "커밋 2", shas[1]: "커밋 1"})
            self.assertEqual(plan.commits_between(shas[2], shas[0], folder), {})  # 서버가 더 새 버전
            for unknown in (other, sha(7)):
                with self.assertRaises(plan.PlanError):
                    plan.commits_between(unknown, shas[2], folder)


class RecordTest(unittest.TestCase):
    def test_record_round_trip_and_changes(self):
        versions = {"order": {"blue": sha(1), "green": sha(2)}, "shop": {"blue": sha(3), "green": sha(3)}}
        record = plan.to_record(versions)
        self.assertEqual(plan.from_record(record), versions)
        self.assertNotIn("\n", record)
        changed = {"order": {"blue": sha(2), "green": sha(2)}, "shop": versions["shop"]}
        self.assertEqual(plan.changes(plan.from_record(record), changed),
                         ["주문 blue %s -> %s" % (sha(1)[:7], sha(2)[:7])])

    def test_description(self):
        result = {"order": {"colors": ["blue"], "prs": [3], "no_color": [4], "without_pr": 0},
                  "shop": {"colors": [], "prs": [], "no_color": [], "without_pr": 0}}
        self.assertEqual(plan.describe(sha(1), result), "%s · 배포 대상: 주문 #3(blue) · 미배포: 주문 #4(색상 없음)" % sha(1)[:7])
        result["order"].update(colors=[], prs=[], no_color=[])
        self.assertEqual(plan.describe(sha(1), result), "%s · 배포 대상 없음" % sha(1)[:7])


if __name__ == "__main__":
    unittest.main()
