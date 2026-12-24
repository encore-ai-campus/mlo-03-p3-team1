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

    def test_switch_changes_only_two_fastapi_lines(self):
        lines, servers, active = self.sw.parse_servers(SAMPLE_CFG)
        self.assertEqual(active, BLUE)
        candidate = self.sw.build_candidate(lines, servers, active, GREEN)

        changed = [(a, b) for a, b in zip(SAMPLE_CFG.splitlines(), candidate.splitlines()) if a != b]
        self.assertEqual(changed, [
            ("    server Fastapi-01 192.168.0.127:8000 check", "    server Fastapi-01 192.168.0.127:8000 check disabled"),
            ("    server Fastapi-02 192.168.0.128:8000 check disabled", "    server Fastapi-02 192.168.0.128:8000 check"),
        ])
        self.assertEqual(self.sw.parse_servers(candidate)[2], GREEN)

    def test_round_trip_restores_original(self):
        lines, servers, active = self.sw.parse_servers(SAMPLE_CFG)
        candidate = self.sw.build_candidate(lines, servers, active, GREEN)
        lines2, servers2, active2 = self.sw.parse_servers(candidate)
        self.assertEqual(self.sw.build_candidate(lines2, servers2, active2, BLUE), SAMPLE_CFG)

    def test_keeps_comment_and_tab(self):
        text = fastapi_block(**{"Fastapi-01": (f"{BLUE}:8000", "check\t# blue"),
                                "Fastapi-02": (f"{GREEN}:8000", "check disabled # green")})
        lines, servers, active = self.sw.parse_servers(text)
        candidate = self.sw.build_candidate(lines, servers, active, GREEN)
        self.assertIn("server Fastapi-01 192.168.0.127:8000 check disabled\t# blue\n", candidate)
        self.assertIn("server Fastapi-02 192.168.0.128:8000 check # green\n", candidate)

    def test_ignores_other_service_on_same_server(self):
        # 같은 서버의 다른 포트에서 실행하는 검색 서비스(search-server)는 전환 대상이 아니며 그대로 둔다.
        search = (f"\nbackend search-server\n    option httpchk GET /health\n"
                  f"    server Search-Primary {GREEN}:8001 check\n"
                  f"    server Search-Backup {BLUE}:8001 check backup\n")
        for text in (SAMPLE_CFG + search, search + SAMPLE_CFG):
            lines, servers, active = self.sw.parse_servers(text)
            self.assertEqual(active, BLUE)
            candidate = self.sw.build_candidate(lines, servers, active, GREEN)
            self.assertEqual(self.sw.parse_servers(candidate)[2], GREEN)
            self.assertIn(search, candidate)

    def test_rejects_unexpected_config(self):
        ok = {"Fastapi-01": (f"{BLUE}:8000", "check"), "Fastapi-02": (f"{GREEN}:8000", "check disabled")}
        cases = {
            "둘 다 활성": (fastapi_block(**{**ok, "Fastapi-02": (f"{GREEN}:8000", "check")}), "한 대여야"),
            "둘 다 disabled": (fastapi_block(**{**ok, "Fastapi-01": (f"{BLUE}:8000", "check disabled")}), "한 대여야"),
            "서버 누락": (fastapi_block(**{"Fastapi-01": ok["Fastapi-01"]}), "두 대가 모두"),
            "backup 옵션": (fastapi_block(**{**ok, "Fastapi-02": (f"{GREEN}:8000", "check disabled backup")}), "지원하지 않는 server 옵션"),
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
                    self.sw.parse_servers(text)
                self.assertIn(message, str(caught.exception))


@unittest.skipUnless(sys.platform.startswith("linux"), "fcntl 이 필요해 Linux에서만 실행")
class FrontendOverlapTest(unittest.TestCase):
    """frontend 작업과 겹칠 때 대기 로직과 전체 전환 흐름 (main)"""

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

        sw = self.sw
        sw.CFG = self.cfg
        sw.LOCK_FILE = str(self.run_dir / "omni-backend-haproxy.lock")
        sw.FRONTEND_STATE_GLOB = str(self.run_dir / "omni-frontend-*.json")
        sw.FRONTEND_WAIT_SECONDS = 4
        sw.VERIFY_SECONDS = 3

        def runtime_states():
            _, _, active = sw.parse_servers(sw.CFG.read_text())
            return {name: ("UP" if ip == active else "MAINT") for ip, name in sw.SERVERS.items()}

        real_sleep = time.sleep
        patches = [
            mock.patch.object(sw, "runtime_states", runtime_states),
            mock.patch.object(sw, "check_health", lambda ip, attempts=3: None),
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

    def run_main(self, *args):
        with mock.patch.object(sys, "argv", ["switch_backend_traffic.py", *args]), \
                mock.patch("sys.stdout", new=io.StringIO()):
            started = time.monotonic()
            self.sw.main()
            return time.monotonic() - started

    def active(self):
        return self.sw.parse_servers(self.cfg.read_text())[2]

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
        with mock.patch.object(sw, "runtime_states", lambda: dict(frozen)):
            with self.assertRaises(sw.SwitchError):
                self.run_main(GREEN)
        self.assertEqual(self.cfg.read_text(), SAMPLE_CFG, "실패 시 원래 설정으로 복구해야 함")
        self.assertEqual(self.commands.count(("systemctl", "reload", "haproxy")), 2)


if __name__ == "__main__":
    unittest.main()
