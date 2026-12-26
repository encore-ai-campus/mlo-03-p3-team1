"""switch_backend_traffic.py 테스트 (표준 라이브러리 unittest, Linux에서 실행)

실행:
    python3 -m unittest discover -s infra/jenkins/backend/tests -v

운영 HAProxy 설정, reload, Runtime API, 헬스 체크는 사용하지 않는다.
설정 파일과 frontend 작업의 상태·백업 파일은 임시 디렉터리로 바꾸고,
haproxy -c / systemctl reload, Runtime API, 헬스 체크는 가짜 함수로 대신한다.
"""
import importlib.util
import io
import os
import shutil
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

SCRIPT = Path(__file__).resolve().parent.parent / "switch_backend_traffic.py"

# 운영 haproxy.cfg 에서 전환과 관련된 부분만 옮긴 예시 설정 (blue 활성, nginx-01 활성)
SAMPLE_CFG = """global
\tstats socket /run/haproxy/admin.sock mode 660 level admin

defaults
\tmode\thttp

frontend webserver
    bind *:80
    acl is_api path_beg /api/
    use_backend fastapi-server if is_api
    default_backend nginx-server

backend nginx-server
    mode http
    balance roundrobin
    option httpchk GET /

    server Nginx-01 192.168.0.125:80 check
    server Nginx-02 192.168.0.126:80 check disabled

backend fastapi-server
    mode http
    balance roundrobin
    option httpchk GET /health

    server Fastapi-01 192.168.0.127:8000 check
    server Fastapi-02 192.168.0.128:8000 check disabled
"""

BLUE = "192.168.0.127"
GREEN = "192.168.0.128"


def load_module():
    spec = importlib.util.spec_from_file_location("switch_backend_traffic", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def fastapi_block(**servers):
    lines = "".join(f"    server {name} {address} {options}\n" for name, (address, options) in servers.items())
    return "backend fastapi-server\n    option httpchk GET /health\n" + lines


@unittest.skipUnless(sys.platform.startswith("linux"), "fcntl 이 필요해 Linux에서만 실행")
class ParseAndBuildTest(unittest.TestCase):
    """설정 파싱과 전환 설정 생성"""

    @classmethod
    def setUpClass(cls):
        cls.sw = load_module()
        cls.service = cls.sw.SERVICES["backend"]

    def test_switch_changes_only_two_fastapi_lines(self):
        lines, servers, active = self.sw.parse_servers(SAMPLE_CFG, self.service)
        self.assertEqual(active, BLUE)
        candidate = self.sw.build_candidate(lines, servers, {BLUE: "disabled", GREEN: "active"})

        changed = [(a, b) for a, b in zip(SAMPLE_CFG.splitlines(), candidate.splitlines()) if a != b]
        self.assertEqual(changed, [
            ("    server Fastapi-01 192.168.0.127:8000 check", "    server Fastapi-01 192.168.0.127:8000 check disabled"),
            ("    server Fastapi-02 192.168.0.128:8000 check disabled", "    server Fastapi-02 192.168.0.128:8000 check"),
        ])
        self.assertEqual(self.sw.parse_servers(candidate, self.service)[2], GREEN)

    def test_round_trip_restores_original(self):
        lines, servers, active = self.sw.parse_servers(SAMPLE_CFG, self.service)
        candidate = self.sw.build_candidate(lines, servers, {BLUE: "disabled", GREEN: "active"})
        lines2, servers2, _ = self.sw.parse_servers(candidate, self.service)
        self.assertEqual(self.sw.build_candidate(lines2, servers2, {BLUE: "active", GREEN: "disabled"}), SAMPLE_CFG)

    def test_keeps_comment_and_tab(self):
        text = fastapi_block(**{"Fastapi-01": (f"{BLUE}:8000", "check\t# blue"),
                                "Fastapi-02": (f"{GREEN}:8000", "check disabled # green")})
        lines, servers, active = self.sw.parse_servers(text, self.service)
        candidate = self.sw.build_candidate(lines, servers, {BLUE: "disabled", GREEN: "active"})
        self.assertIn("server Fastapi-01 192.168.0.127:8000 check disabled\t# blue\n", candidate)
        self.assertIn("server Fastapi-02 192.168.0.128:8000 check # green\n", candidate)

    def test_ignores_other_service_on_same_server(self):
        # 같은 서버의 다른 포트에서 실행하는 검색 서비스(search-server)는 전환 대상이 아니며 그대로 둔다.
        search = (f"\nbackend search-server\n    option httpchk GET /health\n"
                  f"    server Search-Primary {GREEN}:8001 check\n"
                  f"    server Search-Backup {BLUE}:8001 check backup\n")
        for text in (SAMPLE_CFG + search, search + SAMPLE_CFG):
            lines, servers, active = self.sw.parse_servers(text, self.service)
            self.assertEqual(active, BLUE)
            candidate = self.sw.build_candidate(lines, servers, {BLUE: "disabled", GREEN: "active"})
            self.assertEqual(self.sw.parse_servers(candidate, self.service)[2], GREEN)
            self.assertIn(search, candidate)

    def test_rejects_unexpected_config(self):
        ok = {"Fastapi-01": (f"{BLUE}:8000", "check"), "Fastapi-02": (f"{GREEN}:8000", "check disabled")}
        cases = {
            "둘 다 활성": (fastapi_block(**{**ok, "Fastapi-02": (f"{GREEN}:8000", "check")}), "한 대여야"),
            "둘 다 disabled": (fastapi_block(**{**ok, "Fastapi-01": (f"{BLUE}:8000", "check disabled")}), "한 대여야"),
            "서버 누락": (fastapi_block(**{"Fastapi-01": ok["Fastapi-01"]}), "두 대가 모두"),
            "disabled 와 backup 함께": (fastapi_block(**{**ok, "Fastapi-02": (f"{GREEN}:8000", "check disabled backup")}), "하나만"),
            "track 옵션": (fastapi_block(**{**ok, "Fastapi-02": (f"{GREEN}:8000", "check disabled track a/b")}), "지원하지 않는 server 옵션"),
            "다른 백엔드에 FastAPI": (fastapi_block(**ok) + f"backend other\n    server x {BLUE}:8000\n", "밖에서"),
            "다른 백엔드에 포트 없는 FastAPI": (fastapi_block(**ok) + f"backend other\n    server x {BLUE}\n", "밖에서"),
            "다른 백엔드에 포트 범위": (fastapi_block(**ok) + f"backend other\n    server-template x 2 {BLUE}:8000-8001\n", "밖에서"),
            "이름 불일치": (fastapi_block(**ok).replace("Fastapi-02", "api2"), "이름이 다릅니다"),
            "포트 불일치": (fastapi_block(**ok).replace("128:8000", "128:9000"), "예상하지 못한"),
            "default-server": (fastapi_block(**ok).replace("    server Fastapi-01", "    default-server inter 2s\n    server Fastapi-01"), "지원하지 않는 설정"),
        }
        for name, (text, message) in cases.items():
            with self.subTest(name):
                with self.assertRaises(self.sw.SwitchError) as caught:
                    self.sw.parse_servers(text, self.service)
                self.assertIn(message, str(caught.exception))


@unittest.skipUnless(sys.platform.startswith("linux"), "fcntl 이 필요해 Linux에서만 실행")
class SwitchCase(unittest.TestCase):
    """임시 설정 파일과 가짜 HAProxy로 main 을 실행하는 공통 준비"""

    def setUp(self):
        self.sw = load_module()
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.etc = self.tmp / "etc"
        self.run_dir = self.tmp / "run"
        self.etc.mkdir()
        self.run_dir.mkdir()
        self.cfg = self.etc / "haproxy.cfg"
        self.cfg.write_text(SAMPLE_CFG)
        self.commands = []
        self.checked = []
        self.revisions = {BLUE: "old", GREEN: "old"}  # 서버에서 실행 중인 버전. None 이면 응답하지 않는다.
        self.failures = {}  # 헬스 체크가 처음 몇 번 실패할지: {IP: 횟수}
        self.down = {}  # 멈춘 것으로 보일 서버: {이름: 상태}

        sw = self.sw
        sw.CFG = self.cfg
        sw.LOCK_FILE = str(self.run_dir / "omni-backend-haproxy.lock")
        sw.STANDBY_RECORD = str(self.run_dir / "standby-{}.json")
        sw.FRONTEND_STATE_GLOB = str(self.run_dir / "omni-frontend-*.json")
        sw.FRONTEND_WAIT_SECONDS = 4
        sw.VERIFY_SECONDS = 3

        def runtime_states(service):
            _, servers, _ = sw.parse_servers(sw.CFG.read_text(), service)
            # disabled 서버는 멈춰 있어도 MAINT 로 표시된다.
            return {name: "MAINT" if state == sw.DISABLED else self.down.get(name, "UP")
                    for _, name, state in servers.values()}

        def check_health(ip, port, attempts=3):
            self.checked.append((ip, port))
            sw.require(self.revisions[ip] is not None and self.failures.get(ip, 0) < attempts, "헬스 체크 실패")
            return {"status": "ok", "revision": self.revisions[ip]}

        real_sleep = time.sleep
        patches = [
            mock.patch.object(sw, "runtime_states", runtime_states),
            mock.patch.object(sw, "check_health", check_health),
            mock.patch.object(sw, "run", lambda *args: self.commands.append(args)),
            mock.patch.object(sw.os, "geteuid", lambda: 0),
            # 대기 간격만 줄인다 (wait_for_frontend 5초, verify_switch 2초)
            mock.patch.object(sw.time, "sleep", lambda seconds: real_sleep(min(seconds, 0.2))),
        ]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)

    def write_frontend_state(self, age=0.0):
        path = self.run_dir / "omni-frontend-test-1.json"
        path.write_text("{}")
        if age:
            past = time.time() - age
            os.utime(path, (past, past))

    def frontend_switch(self):
        """frontend 전환 흉내: cp -a 백업(이름은 생성 시각 ns, 수정 시각은 원본 그대로) 후 nginx 활성 서버 교체"""
        backup = self.etc / f"haproxy.cfg.omni-{time.time_ns()}.bak"
        shutil.copy2(self.cfg, backup)
        old = os.stat(self.cfg).st_mtime - 3600
        os.utime(backup, (old, old))
        text = self.cfg.read_text()
        text = text.replace("Nginx-01 192.168.0.125:80 check\n", "Nginx-01 192.168.0.125:80 check disabled\n")
        text = text.replace("Nginx-02 192.168.0.126:80 check disabled\n", "Nginx-02 192.168.0.126:80 check\n")
        self.cfg.write_text(text)

    def run_main(self, target=None, *extra, action="switch", service="backend"):
        spec = self.sw.SERVICES[service]
        args = ["--service", service, "--backend", spec.backend, "--port", str(spec.port), "--action", action]
        args += ["--target", target] if target else []
        with mock.patch("sys.stdout", new=io.StringIO()):
            started = time.monotonic()
            self.sw.main([*args, *extra])
            return time.monotonic() - started

    def active(self):
        return self.sw.parse_servers(self.cfg.read_text(), self.sw.SERVICES["backend"])[2]


@unittest.skipUnless(sys.platform.startswith("linux"), "fcntl 이 필요해 Linux에서만 실행")
class FrontendOverlapTest(SwitchCase):
    """frontend 작업과 겹칠 때 대기 로직과 전체 전환 흐름 (main)"""

    def test_waits_for_frontend_then_switches_on_latest_config(self):
        self.write_frontend_state()
        timer = threading.Timer(1.5, self.frontend_switch)
        timer.start()
        self.addCleanup(timer.cancel)

        took = self.run_main(GREEN)
        timer.join()

        self.assertGreater(took, 1.2, "frontend 작업을 기다려야 함")
        self.assertLess(took, 3.5, "frontend 전환이 끝나면 바로 진행해야 함")
        self.assertEqual(self.active(), GREEN)
        text = self.cfg.read_text()
        self.assertIn("Nginx-01 192.168.0.125:80 check disabled\n", text, "frontend 변경이 유지되어야 함")
        self.assertIn(("systemctl", "reload", "haproxy"), self.commands)

    def test_no_wait_when_frontend_already_switched(self):
        self.write_frontend_state()
        time.sleep(0.05)
        self.frontend_switch()

        took = self.run_main(GREEN)

        self.assertLess(took, 1.0, "cp -a 백업의 예전 수정 시각 때문에 기다리면 안 됨")
        self.assertEqual(self.active(), GREEN)

    def test_no_wait_for_stale_frontend_state(self):
        self.write_frontend_state(age=self.sw.FRONTEND_STATE_MAX_AGE + 60)

        took = self.run_main(GREEN)

        self.assertLess(took, 1.0)
        self.assertEqual(self.active(), GREEN)

    def test_proceeds_after_max_wait(self):
        self.write_frontend_state()

        took = self.run_main(GREEN)

        self.assertGreaterEqual(took, self.sw.FRONTEND_WAIT_SECONDS)
        self.assertLess(took, self.sw.FRONTEND_WAIT_SECONDS + 2)
        self.assertEqual(self.active(), GREEN)

    def test_dry_run_does_not_wait_or_change(self):
        self.write_frontend_state()

        took = self.run_main(GREEN, "--dry-run")

        self.assertLess(took, 1.0)
        self.assertEqual(self.cfg.read_text(), SAMPLE_CFG)
        self.assertNotIn(("systemctl", "reload", "haproxy"), self.commands)

    def test_target_already_active_is_noop(self):
        took = self.run_main(BLUE)

        self.assertLess(took, 1.0)
        self.assertEqual(self.cfg.read_text(), SAMPLE_CFG)
        self.assertEqual(self.commands, [])

    def test_restores_backup_when_switch_not_confirmed(self):
        sw = self.sw
        # reload 후에도 Runtime API 상태가 바뀌지 않는 경우
        frozen = {"Fastapi-01": "UP", "Fastapi-02": "MAINT"}
        with mock.patch.object(sw, "runtime_states", lambda service: dict(frozen)):
            with self.assertRaises(sw.SwitchError):
                self.run_main(GREEN)
        self.assertEqual(self.cfg.read_text(), SAMPLE_CFG, "실패 시 원래 설정으로 복구해야 함")
        self.assertEqual(self.commands.count(("systemctl", "reload", "haproxy")), 2)


ORDER_CFG = SAMPLE_CFG + f"""
backend order-server
    option httpchk GET /health
    server Order-01 {BLUE}:8004 check
    server Order-02 {GREEN}:8004 check disabled

backend search-server
    server Search-Primary {GREEN}:8001 check
    server Search-Backup {BLUE}:8001 check backup
"""


@unittest.skipUnless(sys.platform.startswith("linux"), "fcntl 이 필요해 Linux에서만 실행")
class StandbyTest(SwitchCase):
    """서비스별 전환과 예비 서버(backup) 상태 변경"""

    def setUp(self):
        super().setUp()
        self.cfg.write_text(ORDER_CFG)

    def order(self, action, target=None, *extra):
        return self.run_main(target, *extra, action=action, service="order")

    def expect(self, blue, green):
        """주문 서버 두 줄만 바뀌고 나머지 설정은 그대로인지 확인한다."""
        expected = ORDER_CFG.replace(f"{BLUE}:8004 check\n", f"{BLUE}:8004 check{blue}\n")
        expected = expected.replace(f"{GREEN}:8004 check disabled\n", f"{GREEN}:8004 check{green}\n")
        self.assertEqual(self.cfg.read_text(), expected)

    def test_deploy_cycle(self):
        self.order("standby-on")
        self.expect("", " backup")
        self.assertEqual(set(self.checked), {(BLUE, 8004), (GREEN, 8004)}, "두 서버에서 그 서비스의 포트를 확인해야 함")
        self.order("standby-off")
        self.expect("", " disabled")
        self.order("switch", GREEN)
        self.expect(" disabled", "")
        self.order("standby-on")
        self.expect(" backup", "")

    def test_switch_from_backup_disables_old_server(self):
        self.order("standby-on")
        self.order("switch", GREEN)
        self.expect(" disabled", "")

    def test_switch_to_backup_when_active_is_down(self):
        self.order("standby-on")
        self.down = {"Order-01": "DOWN"}
        self.order("switch", GREEN)
        self.expect(" disabled", "")

    def test_same_state_is_noop(self):
        self.order("standby-off")
        self.expect("", " disabled")
        self.assertEqual(self.commands, [])

    def test_standby_is_kept_when_active_is_down(self):
        # 예비 서버가 요청을 이어받고 있을 때 빼면 서비스가 멈춘다.
        self.order("standby-on")
        self.down = {"Order-01": "DOWN"}
        with self.assertRaisesRegex(self.sw.SwitchError, "활성 서버가 UP 상태가 아니라"):
            self.order("standby-off")
        self.expect("", " backup")

    def test_unhealthy_standby_is_not_enabled(self):
        with mock.patch.object(self.sw, "check_health", side_effect=self.sw.SwitchError("헬스 체크 실패")):
            with self.assertRaises(self.sw.SwitchError):
                self.order("standby-on")
        self.expect("", " disabled")

    def test_standby_on_requires_same_known_version(self):
        for revisions in ({BLUE: "new", GREEN: "old"}, {BLUE: "", GREEN: ""}, {BLUE: None, GREEN: "old"}):
            with self.subTest(revisions), self.assertRaisesRegex(self.sw.SwitchError, "같은 버전으로 정상인지"):
                self.revisions = revisions
                self.order("standby-on")
            self.expect("", " disabled")

    def start_deploy(self):
        self.order("standby-on")
        self.order("standby-off")
        self.expect("", " disabled")

    def test_standby_off_retries_version_check(self):
        self.order("standby-on")
        self.failures = {GREEN: 1}
        self.order("standby-off")
        self.failures = {}
        self.order("standby-restore")
        self.expect("", " backup")

    def test_standby_off_stops_when_version_is_unknown(self):
        # 버전을 모르는 채로 빼면 배포가 실패했을 때 standby-restore 로 되돌릴 수 없다.
        self.order("standby-on")
        self.commands.clear()
        for ip in (BLUE, GREEN):
            for unknown in (None, ""):  # 응답 없음, revision 이 없는 구버전
                with self.subTest(ip=ip, unknown=unknown):
                    self.revisions = {BLUE: "old", GREEN: "old", ip: unknown}
                    with self.assertRaisesRegex(self.sw.SwitchError, "버전을 확인하지 못해"):
                        self.order("standby-off")
                    self.expect("", " backup")
        self.assertEqual(self.commands, [], "HAProxy 설정을 건드리지 않아야 함")

    def test_standby_off_with_unknown_version_when_allowed(self):
        self.order("standby-on")
        self.revisions[GREEN] = None
        self.order("standby-off", None, "--allow-unknown-revision")
        self.expect("", " disabled")
        self.order("standby-off")  # 이미 빠져 있으면 버전을 확인하지 않고 끝난다.
        with self.assertRaises(self.sw.SwitchError):
            self.order("standby-restore")
        self.expect("", " disabled")

    def test_allow_unknown_version_still_requires_active_up(self):
        self.order("standby-on")
        self.down = {"Order-01": "DOWN"}
        with self.assertRaisesRegex(self.sw.SwitchError, "활성 서버가 UP 상태가 아니라"):
            self.order("standby-off", None, "--allow-unknown-revision")
        self.expect("", " backup")

    def test_restore_when_nothing_changed(self):
        self.start_deploy()
        self.order("standby-restore")
        self.expect("", " backup")
        # 이미 켜져 있으면(standby-off 가 설정을 되돌린 경우 등) 그대로 둔다.
        self.order("standby-off")
        self.order("standby-on")
        with self.assertRaisesRegex(self.sw.SwitchError, "기록이 없어"):
            self.order("standby-restore")
        self.expect("", " backup")

    def test_restore_refuses_changed_version(self):
        self.start_deploy()
        for revisions in ({BLUE: "old", GREEN: "new"}, {BLUE: "new", GREEN: "new"}, {BLUE: "old", GREEN: None}):
            with self.subTest(revisions), self.assertRaises(self.sw.SwitchError):
                self.revisions = revisions
                self.order("standby-restore")
            self.expect("", " disabled")

    def test_restore_refuses_after_switch(self):
        self.start_deploy()
        record = Path(self.sw.STANDBY_RECORD.format("order"))
        saved = record.read_text()
        self.order("switch", GREEN)
        self.assertFalse(record.exists())
        record.write_text(saved)  # 기록이 남아 있어도 활성 서버가 바뀌었으면 거부한다.
        with self.assertRaisesRegex(self.sw.SwitchError, "배포 전과 활성 서버나 버전이 달라"):
            self.order("standby-restore")
        self.expect(" disabled", "")

    def test_restore_refuses_when_active_is_down(self):
        self.start_deploy()
        self.down = {"Order-01": "DOWN"}
        with self.assertRaisesRegex(self.sw.SwitchError, "활성 서버가 UP 상태가 아니라"):
            self.order("standby-restore")
        self.expect("", " disabled")

    def test_old_record_is_not_reused(self):
        Path(self.sw.STANDBY_RECORD.format("order")).write_text("{}")
        self.order("standby-off")  # 이미 disabled 라 바꾸지 않는 경우
        with self.assertRaisesRegex(self.sw.SwitchError, "기록이 없어"):
            self.order("standby-restore")

    def test_restores_when_standby_does_not_come_up(self):
        with mock.patch.object(self.sw, "runtime_states", lambda service: {"Order-01": "UP", "Order-02": "MAINT"}):
            with self.assertRaises(self.sw.SwitchError):
                self.order("standby-on")
        self.expect("", " disabled")

    def test_dry_run_changes_nothing(self):
        self.order("standby-on", None, "--dry-run")
        self.expect("", " disabled")
        self.assertNotIn(("systemctl", "reload", "haproxy"), self.commands)

    def test_backend_switch_leaves_other_services(self):
        self.run_main(GREEN)
        self.assertEqual(self.active(), GREEN)
        tail = ORDER_CFG[ORDER_CFG.index("backend order-server"):]
        self.assertTrue(self.cfg.read_text().endswith(tail))

    def test_rejects_wrong_arguments_before_reading_config(self):
        base = ["--service", "order", "--backend", "order-server", "--port", "8004", "--action", "switch"]
        cases = {
            "다른 동작에 버전 확인 생략": ([*base, "--target", GREEN, "--allow-unknown-revision"], "standby-off 에서만"),
            "다른 서비스의 포트": ([*base[:5], "8000", *base[6:], "--target", GREEN], "서비스의 값이 아닙니다"),
            "다른 서비스의 백엔드": ([*base[:3], "fastapi-server", *base[4:], "--target", GREEN], "서비스의 값이 아닙니다"),
            "대상 없음": (base, "--target"),
            "모르는 서버": ([*base, "--target", "192.168.0.129"], "--target"),
            "standby 에 대상 지정": ([*base[:-1], "standby-on", "--target", GREEN], "--target"),
        }
        self.cfg.unlink()
        for name, (args, message) in cases.items():
            with self.subTest(name), self.assertRaises(self.sw.SwitchError) as caught:
                self.sw.main(args)
            self.assertIn(message, str(caught.exception))
        for missing in (0, 2, 4, 6):
            with self.subTest(f"{base[missing]} 누락"), mock.patch("sys.stderr", new=io.StringIO()), \
                    self.assertRaises(SystemExit):
                self.sw.main(base[:missing] + base[missing + 2:] + ["--target", GREEN])


if __name__ == "__main__":
    unittest.main()
