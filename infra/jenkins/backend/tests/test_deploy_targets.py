"""배포 대상 검증 테스트: 값이 빠지거나 섞이면 서버를 바꾸기 전에 중단하는지, 네 파일의 값이 같은지 확인한다.

deploy_backend.sh 를 실제로 실행하지만 systemctl 은 가짜이고, 이 컴퓨터에 없는 배포 폴더를 확인하는 곳에서 끝난다.
"""
import importlib.util
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent.parent
TARGETS = {
    "backend": ("/home/test/omni_backend", "omni_backend", "8000", "app.main:app"),
    "user": ("/home/test/omni_user", "omni_user", "8002", "services.user.main:app"),
    "product": ("/home/test/omni_product", "omni_product", "8003", "services.product.main:app"),
    "order": ("/home/test/omni_order", "omni_order", "8004", "services.order.main:app"),
    "inventory": ("/home/test/omni_inventory", "omni_inventory", "8005", "services.inventory.main:app"),
}
NAMES = ("DEPLOY_ROOT", "SERVICE_NAME", "APP_PORT", "APP_MODULE")
BASH = shutil.which("bash")


def read(name):
    return (HERE / name).read_text(encoding="utf-8")


def exec_start(root, module, port):
    python = f"{root}/current/venv/bin/python"
    return f"{{ path={python} ; argv[]={python} -m uvicorn {module} --host 0.0.0.0 --port {port} ; ignore_errors=no }}"


def write_command(path, body):
    path.write_bytes(f"#!/bin/sh\n{body}\n".encode("utf-8"))
    path.chmod(path.stat().st_mode | stat.S_IXUSR)


@unittest.skipUnless(BASH, "bash 가 필요합니다.")
class DeployScriptTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.calls = self.tmp / "calls.txt"
        stub = self.tmp / "systemctl"
        write_command(stub, 'echo "$*" >> "$FAKE_CALLS"\nprintf "%s\\n" "$FAKE_EXEC_START"')

    def deploy(self, values, unit):
        env = {k: v for k, v in os.environ.items() if k not in NAMES}
        env.update({k: v for k, v in zip(NAMES, values) if v is not None})
        env.update(FAKE_EXEC_START=unit, FAKE_CALLS=self.calls.as_posix(), MSYS_NO_PATHCONV="1", MSYS2_ENV_CONV_EXCL="*",
                   PATH=str(self.tmp) + os.pathsep + env["PATH"])
        result = subprocess.run([BASH, "deploy_backend.sh", "test-release"], cwd=HERE, env=env, timeout=30,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        self.assertNotEqual(result.returncode, 0)
        if self.calls.exists():
            self.assertNotIn("restart", self.calls.read_text())
        return result.stdout.decode("utf-8", "replace")

    def test_allowed_targets_pass_validation(self):
        for name, values in TARGETS.items():
            with self.subTest(name):
                root, _, port, module = values
                self.assertIn(f"배포 파일이 없습니다: {root}/incoming/test-release", self.deploy(values, exec_start(root, module, port)))

    def test_missing_value_stops(self):
        root, _, port, module = TARGETS["order"]
        for index, name in enumerate(NAMES):
            for empty in (None, ""):
                with self.subTest(name, empty=empty):
                    values = list(TARGETS["order"])
                    values[index] = empty
                    self.assertIn(f"{name} 값이 없습니다", self.deploy(values, exec_start(root, module, port)))

    def test_mixed_values_stop(self):
        root, _, port, module = TARGETS["order"]
        for index, name in enumerate(NAMES):
            with self.subTest(name):
                values = list(TARGETS["order"])
                values[index] = TARGETS["backend"][index]
                self.assertIn("허용하지 않은 배포 대상 조합", self.deploy(values, exec_start(root, module, port)))

    def test_registered_service_must_match(self):
        root, _, port, module = TARGETS["order"]
        other = TARGETS["backend"]
        for name, unit in {
            "등록 안 됨": "",
            "다른 앱": exec_start(root, other[3], port),
            "다른 포트": exec_start(root, module, "8000"),
            "앞부분만 같은 포트": exec_start(root, module, "80041"),
            "다른 폴더": exec_start(other[0], module, port),
        }.items():
            with self.subTest(name):
                self.assertIn("실행 명령이 배포 대상과 다릅니다", self.deploy(TARGETS["order"], unit))


@unittest.skipUnless(sys.platform.startswith("linux") and os.name == "posix", "심볼릭 링크와 flock 이 필요해 Linux에서만 실행")
class DeployFlowTest(unittest.TestCase):
    """임시 폴더와 가짜 서버 명령으로 주문 서비스 배포 전 과정을 실행한다."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.root = self.tmp / "home/omni_order"
        (self.root / "shared").mkdir(parents=True)
        (self.root / "shared/.env").write_text("")
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        self.log = self.tmp / "restart.txt"
        # 허용 폴더(/home/test)만 임시 폴더로 바꾼 사본을 실행한다.
        self.script = self.tmp / "deploy_backend.sh"
        self.script.write_text(read("deploy_backend.sh").replace("/home/test/", f"{self.tmp}/home/"), encoding="utf-8")

        unit = exec_start(self.root, "services.order.main:app", "8004")
        write_command(self.bin / "systemctl", f'''case "$*" in
*ExecStart*) echo "{unit}" ;;
*MainPID*) echo 123 ;;
esac''')
        write_command(self.bin / "sudo", f'''case "$*" in
"-n -l") echo "NOPASSWD: /usr/bin/systemctl restart omni_order" ;;
*) echo "$*" >> "{self.log}" ;;
esac''')
        write_command(self.bin / "ss", "echo 'users:((python,pid=123,fd=6))'")
        write_command(self.bin / "journalctl", "echo log")
        # 실행 중인 릴리스의 커밋과 openapi.json 을 돌려준다.
        write_command(self.bin / "curl", f'''case "$*" in
*/health) printf '{{"status":"ok","revision":"%s"}}' "$(cat "{self.root}/current/REVISION")" ;;
*) cat "{self.root}/current/openapi.json" ;;
esac''')
        write_command(self.bin / "python", f'''case "$*" in
--version) echo "Python 3.14" ;;
"-m venv "*) mkdir -p "$3/bin" && cp "$0" "$3/bin/python" ;;
"-c import services.order.main") [ ! -f broken ] ;;
*" services.order.main:app") exec "{sys.executable}" "$@" ;;
"-m pip "*) ;;
*) echo "예상하지 못한 실행: $*"; exit 1 ;;
esac''')

    ORDER_PATHS = ("/api/v1/user/auth/checkout", "/api/v1/admin/orders")

    def deploy(self, release, paths=ORDER_PATHS, broken=False):
        source = self.tmp / f"source-{release}"
        source.mkdir()
        (source / "requirements.txt").write_text("fastapi")
        # paths 는 실행 중인 앱이 응답하는 주소다. 배포한 코드의 앱은 항상 주문 주소만 가진다.
        (source / "openapi.json").write_text(json.dumps({"paths": dict.fromkeys(paths, {})}))
        (source / "services/order").mkdir(parents=True)
        (source / "services/order/main.py").write_text(
            f"class app:\n    openapi = staticmethod(lambda: {{'paths': dict.fromkeys({self.ORDER_PATHS!r})}})\n")
        if broken:
            (source / "broken").write_text("")
        incoming = self.root / "incoming" / release
        incoming.mkdir(parents=True)
        subprocess.run(["tar", "-czf", str(incoming / "backend_release.tar.gz"), "-C", str(source), "."], check=True)
        (incoming / "REVISION").write_text(f"commit-{release}")
        env = {**os.environ, "PATH": f"{self.bin}:{os.environ['PATH']}", "PYTHON_BIN": str(self.bin / "python"),
               "HEALTH_RETRIES": "1", **dict(zip(NAMES, (str(self.root), *TARGETS["order"][1:])))}
        result = subprocess.run([BASH, str(self.script), release], env=env, timeout=60,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        return result.returncode, result.stdout.decode("utf-8")

    def current(self):
        return (self.root / "current").resolve().name

    def restarts(self):
        return self.log.read_text().count("restart omni_order") if self.log.exists() else 0

    def test_deploy_then_rollback_when_other_app_is_running(self):
        code, output = self.deploy("r1")
        self.assertEqual(code, 0, output)
        self.assertEqual((self.current(), self.restarts()), ("r1", 1))
        self.assertEqual((self.root / "current/REVISION").read_text(), "commit-r1")
        self.assertIn("API 확인 성공", output)

        # 헬스 체크는 통과하지만 주문 API가 없는 앱
        code, output = self.deploy("r2", paths=("/api/v1/user/products/stock",))
        self.assertNotEqual(code, 0)
        self.assertIn("API 정의에 /api/v1/user/auth/checkout 가 없습니다", output)
        self.assertIn("롤백 완료", output)
        self.assertIn("현재 commit-r1 -> 배포 commit-r2", output)
        self.assertEqual((self.current(), self.restarts()), ("r1", 3))

    def test_rollback_when_integrated_app_is_running(self):
        self.assertEqual(self.deploy("r1")[0], 0)
        code, output = self.deploy("r2", paths=(*self.ORDER_PATHS, "/api/v1/user/auth/login"))
        self.assertNotEqual(code, 0)
        self.assertIn("배포한 앱에 없는 주소: ['/api/v1/user/auth/login']", output)
        self.assertIn("롤백 완료", output)
        self.assertEqual(self.current(), "r1")

    def test_import_failure_keeps_current_release(self):
        self.assertEqual(self.deploy("r1")[0], 0)
        code, output = self.deploy("r2", broken=True)
        self.assertNotEqual(code, 0)
        self.assertIn("services.order.main:app import 에 실패", output)
        self.assertEqual((self.current(), self.restarts()), ("r1", 1))


class ConsistencyTest(unittest.TestCase):
    """배포 대상 값은 네 파일에 따로 적혀 있다. 한쪽만 바꾸면 여기서 실패한다."""

    def test_ports_and_names_are_not_shared(self):
        for index in range(4):
            self.assertEqual(len({values[index] for values in TARGETS.values()}), len(TARGETS))

    def test_deploy_script(self):
        found = set(re.findall(r'^    "(omni_\S+) (\S+) (\d+) (\S+)"\)', read("deploy_backend.sh"), re.M))
        self.assertEqual(found, {(service, root, port, module) for root, service, port, module in TARGETS.values()})

    def test_setup_script(self):
        text = read("setup_backend_server.sh")
        found = re.findall(r"^    (\w+)\)\s+SERVICE_NAME=(\S+);\s+APP_PORT=(\d+);\s+APP_MODULE=(\S+) ;;", text, re.M)
        self.assertEqual(sorted(found), sorted((name, *values[1:]) for name, values in TARGETS.items()))
        self.assertIn("ExecStart=${DEPLOY_ROOT}/current/venv/bin/python -m uvicorn ${APP_MODULE} --host 0.0.0.0 --port ${APP_PORT}\n", text)

    def test_jenkinsfile_and_switch_script(self):
        rows = re.findall(r"^    (\w+)\s*: \[label: '(\w+)', root: '(\w+)', port: '(\d+)', module: '([^']+)',\s+"
                          r"haproxy: '([^']+)', blue: '([^']+)', green: '([^']+)'", read("Jenkinsfile"), re.M)
        self.assertEqual({r[0]: (f"/home/test/{r[2]}", r[2], r[3], r[4]) for r in rows}, TARGETS)
        spec = importlib.util.spec_from_file_location("switch_backend_traffic", HERE / "switch_backend_traffic.py")
        switch = importlib.util.module_from_spec(spec)
        with mock.patch.dict(sys.modules, {} if sys.platform.startswith("linux") else {"fcntl": mock.Mock()}):
            spec.loader.exec_module(switch)
        self.assertEqual({r[0]: (r[5], int(r[3]), {"192.168.0.127": r[6], "192.168.0.128": r[7]}) for r in rows},
                         {name: tuple(service) for name, service in switch.SERVICES.items()})


@unittest.skipUnless(BASH, "bash 가 필요합니다.")
class RunningAppCheckTest(unittest.TestCase):
    """deploy_backend.sh 의 check_api 를 꺼내 실행한다. curl 과 배포한 앱은 가짜다."""

    USER = ["/health", "/login", "/session"]
    ALL = USER + ["/checkout"]

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        (self.tmp / "venv/bin").mkdir(parents=True)
        write_command(self.tmp / "venv/bin/python", f'exec "{Path(sys.executable).as_posix()}" "$@"')
        write_command(self.tmp / "curl", 'for url; do :; done\ncase "$url" in */health) cat health.json ;; *) cat spec.json ;; esac')
        (self.tmp / "REVISION").write_text("abc1234\n", encoding="utf-8")

    def check(self, served, deployed=USER, revision="abc1234"):
        (self.tmp / "fake_app.py").write_text(
            f"class app:\n    openapi = staticmethod(lambda: {{'paths': dict.fromkeys({deployed!r})}})\n", encoding="utf-8")
        (self.tmp / "spec.json").write_text(json.dumps({"paths": dict.fromkeys(served, {})}), encoding="utf-8")
        (self.tmp / "health.json").write_text(f'{{"status":"ok","revision":"{revision}"}}', encoding="utf-8")
        function = re.search(r"^check_api\(\) \{\n.*?^\}\n", read("deploy_backend.sh"), re.M | re.S).group()
        script = ('set -Eeuo pipefail\nlog() { echo "$*"; }\nPATH="$PWD:$PATH"\nRELEASE_DIR="$PWD"\nAPP_PORT=8002\n'
                  'HEALTH_URL=http://127.0.0.1:8002/health\nAPP_MODULE=fake_app:app\nREQUIRED_PATHS=(/login /session)\n'
                  + function + "if check_api; then exit 0; else exit 1; fi\n")
        (self.tmp / "check.sh").write_bytes(script.encode("utf-8"))
        result = subprocess.run([BASH, "check.sh"], cwd=self.tmp, timeout=30, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                env={**os.environ, "PYTHONIOENCODING": "utf-8"})
        return result.returncode, result.stdout.decode("utf-8", "replace")

    def test_same_app_passes(self):
        code, output = self.check(self.USER)
        self.assertEqual(code, 0, output)

    def test_integrated_app_on_service_port_fails(self):
        # 통합 앱에는 필요한 주소가 모두 있어 예전 검사로는 통과했다.
        code, output = self.check(self.ALL)
        self.assertEqual(code, 1)
        self.assertIn("/checkout", output)

    def test_missing_path_fails(self):
        for served, deployed in ((self.USER, self.ALL), (["/health", "/login"], ["/health", "/login"])):
            with self.subTest(served=served):
                self.assertEqual(self.check(served, deployed)[0], 1)

    def test_other_revision_fails(self):
        code, output = self.check(self.USER, revision="old9999")
        self.assertEqual(code, 1)
        self.assertIn("abc1234", output)

    def test_release_without_revision_checks_only_paths(self):
        (self.tmp / "REVISION").unlink()
        self.assertEqual(self.check(self.USER, revision="old9999")[0], 0)


if __name__ == "__main__":
    unittest.main()
