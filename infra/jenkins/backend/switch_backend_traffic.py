#!/usr/bin/env python3
"""HAProxy fastapi-server 백엔드의 활성 FastAPI 서버를 전환한다. (HAProxy 서버에서 root로 실행)

사용법:
    python3 switch_backend_traffic.py <대상 서버 IP> [--dry-run]

동작:
    1. haproxy.cfg 의 fastapi-server 백엔드에서 활성 서버(disabled 없음)와 대기 서버를 확인한다.
    2. 대상 서버가 이미 활성이면 상태만 확인하고 끝낸다.
    3. 대상 서버의 GET /health 를 확인한다.
    4. 두 server 줄의 disabled 표시만 바꾼 설정을 haproxy -c 로 검사하고, 백업 후 적용해 reload 한다.
    5. Runtime API 로 대상 서버 UP, 이전 서버 MAINT 를 확인한다. 실패하면 백업으로 되돌린다.

설정을 읽기 전에, frontend 작업이 점검 후 전환 전 단계에 있으면 끝날 때까지 기다린다.
--dry-run 은 1~4의 검사까지만 하고(기다리지 않음) 설정을 바꾸지 않는다.
haproxy.cfg 를 파일 전체로 비교하는 frontend 작업과 같은 방식(설정 파일 수정 + reload)을 쓴다.
Runtime API 로만 바꾸면 frontend 작업의 reload 때 설정 파일 상태로 되돌아가기 때문이다.
"""
import csv
import fcntl
import glob
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

CFG = Path("/etc/haproxy/haproxy.cfg")
BACKEND = "fastapi-server"
SERVERS = {"192.168.0.127": "Fastapi-01", "192.168.0.128": "Fastapi-02"}
APP_PORT = 8000
ADMIN_SOCKET = "/run/haproxy/admin.sock"
LOCK_FILE = "/run/omni-backend-haproxy.lock"
BACKUP_PREFIX = "haproxy.cfg.omni-backend-"
KEEP_BACKUPS = 10
# frontend 작업이 남기는 파일: 점검 시 상태 파일, 전환 시 백업 파일(haproxy.cfg.omni-<생성 시각 ns>.bak)
# 백업은 cp -a 로 만들어 수정 시각이 원본 그대로이므로, 생성 시각은 파일 이름에서 읽는다.
FRONTEND_STATE_GLOB = "/run/omni-frontend-*.json"
FRONTEND_BACKUP_PATTERN = re.compile(r"^haproxy\.cfg\.omni-(\d+)\.bak$")
FRONTEND_WAIT_SECONDS = 180
FRONTEND_STATE_MAX_AGE = 300
VERIFY_SECONDS = 30
SECTION_KEYWORDS = {
    "backend", "frontend", "listen", "global", "defaults", "peers", "resolvers",
    "userlist", "cache", "mailers", "program", "ring", "http-errors",
}


class SwitchError(RuntimeError):
    pass


def log(message):
    print(f"[haproxy {time.strftime('%H:%M:%S')}] {message}", flush=True)


def require(condition, message):
    if not condition:
        raise SwitchError(message)


def is_fastapi_line(line):
    """FastAPI 서버 주소가 있는 줄인지 확인한다.

    같은 서버에서 다른 포트로 실행하는 서비스(예: search-server 8001)는 제외한다.
    포트가 없거나 범위로 적혀 있으면 구분할 수 없으므로 FastAPI 줄로 본다.
    """
    for ip in SERVERS:
        for port in re.findall(rf"(?<![\d.]){re.escape(ip)}(?![\d.])(?::(\S+))?", line):
            if not port.isdigit() or int(port) == APP_PORT:
                return True
    return False


def parse_servers(text):
    """fastapi-server 백엔드의 server 줄을 찾는다. {ip: (줄 번호, 이름, disabled 여부)}"""
    lines = text.splitlines(True)
    inside = False
    servers = {}
    for index, line in enumerate(lines):
        tokens = line.partition("#")[0].split()
        if not tokens:
            continue
        if tokens[0] in SECTION_KEYWORDS:
            inside = tokens == ["backend", BACKEND]
            continue
        if tokens[0] in ("server", "server-template") and is_fastapi_line(line):
            require(inside, f"{BACKEND} 밖에서 FastAPI 서버 줄을 발견했습니다: {line.strip()}")
        if not inside:
            continue
        require(tokens[0] not in ("server-template", "default-server", "use-server"),
                f"지원하지 않는 설정입니다: {line.strip()}")
        if tokens[0] == "server":
            require(len(tokens) >= 3, f"server 줄 형식 오류: {line.strip()}")
            name, address = tokens[1], tokens[2]
            ip = address.split(":")[0]
            require(ip in SERVERS and ip not in servers and address == f"{ip}:{APP_PORT}",
                    f"예상하지 못한 server 줄입니다: {line.strip()}")
            require(name == SERVERS[ip], f"서버 이름이 다릅니다: {name} (예상 {SERVERS[ip]})")
            options = tokens[3:]
            require(not set(options) & {"backup", "enabled", "track", "redir", "usesrc"},
                    f"지원하지 않는 server 옵션입니다: {line.strip()}")
            require(options.count("disabled") <= 1, f"disabled 가 중복되었습니다: {line.strip()}")
            servers[ip] = (index, name, "disabled" in options)
    require(set(servers) == set(SERVERS), f"{BACKEND} 에 FastAPI 서버 두 대가 모두 있어야 합니다: {sorted(servers)}")
    active = [ip for ip, (_, _, disabled) in servers.items() if not disabled]
    require(len(active) == 1, f"활성 서버(disabled 없음)는 한 대여야 합니다: {active}")
    return lines, servers, active[0]


def build_candidate(lines, servers, active, target):
    """활성 서버 줄에 disabled 를 붙이고 대상 서버 줄에서 disabled 를 뺀다."""
    lines = list(lines)
    for ip in (active, target):
        index = servers[ip][0]
        raw = lines[index]
        newline = "\n" if raw.endswith("\n") else ""
        body, sep, comment = raw[: len(raw) - len(newline)].partition("#")
        stripped = body.rstrip()
        trailing = body[len(stripped):]
        if ip == active:
            body = stripped + " disabled" + trailing
        else:
            body, count = re.subn(r"[ \t]+disabled(?!\S)", "", body)
            require(count == 1, f"disabled 표시가 모호합니다: {raw.strip()}")
        lines[index] = body + sep + comment + newline
    return "".join(lines)


def runtime_states():
    with socket.socket(socket.AF_UNIX) as sock:
        sock.settimeout(5)
        sock.connect(ADMIN_SOCKET)
        sock.sendall(b"show stat\n")
        data = b""
        while chunk := sock.recv(65536):
            data += chunk
    rows = csv.DictReader(data.decode().lstrip("# ").splitlines())
    return {row["svname"]: row["status"] for row in rows
            if row.get("pxname") == BACKEND and row.get("svname") != "BACKEND"}


def check_health(ip, attempts=3):
    url = f"http://{ip}:{APP_PORT}/health"
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    for attempt in range(1, attempts + 1):
        try:
            with opener.open(url, timeout=5) as response:
                body = json.loads(response.read().decode())
                if response.status == 200 and body.get("status") == "ok":
                    return
        except Exception as error:  # noqa: BLE001 - 재시도 후 마지막에 실패 처리
            log(f"{url} 확인 실패 ({attempt}/{attempts}): {error}")
        time.sleep(2)
    raise SwitchError(f"대상 서버 헬스 체크 실패: {url}")


def run(*args):
    subprocess.run(args, check=True, stdout=sys.stderr, stderr=sys.stderr, timeout=60)


def acquire_lock():
    handle = open(LOCK_FILE, "a")
    deadline = time.time() + 120
    while True:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return handle
        except BlockingIOError:
            require(time.time() < deadline, "다른 백엔드 전환이 끝나지 않았습니다.")
            time.sleep(2)


def wait_for_frontend():
    """frontend 작업이 점검(상태 파일 기록) 후 전환(백업 생성) 전이면 기다린다."""
    deadline = time.time() + FRONTEND_WAIT_SECONDS
    while True:
        states = [os.path.getmtime(path) for path in glob.glob(FRONTEND_STATE_GLOB)]
        backups = [int(match.group(1)) / 1e9 for match in
                   (FRONTEND_BACKUP_PATTERN.match(path.name) for path in CFG.parent.iterdir()) if match]
        latest_state = max(states, default=0)
        latest_backup = max(backups, default=0)
        in_progress = latest_state > latest_backup and time.time() - latest_state < FRONTEND_STATE_MAX_AGE
        if not in_progress:
            return
        if time.time() >= deadline:
            log("frontend 작업이 끝나지 않았지만 대기 시간을 넘겨 전환을 진행합니다.")
            return
        log("frontend 작업이 HAProxy 전환 중이라 기다립니다.")
        time.sleep(5)


def verify_switch(target_name, old_name):
    deadline = time.time() + VERIFY_SECONDS
    states = {}
    while time.time() < deadline:
        time.sleep(2)
        try:
            states = runtime_states()
        except OSError as error:
            log(f"Runtime API 조회 실패: {error}")
            continue
        if states.get(target_name) == "UP" and states.get(old_name) == "MAINT":
            log(f"전환 확인: {states}")
            return
    raise SwitchError(f"전환 후 상태가 예상과 다릅니다: {states}")


def reload_haproxy(path=CFG):
    run("haproxy", "-c", "-q", "-f", str(path))
    run("systemctl", "reload", "haproxy")


def prune_backups():
    backups = sorted(CFG.parent.glob(BACKUP_PREFIX + "*.bak"))
    for old in backups[:-KEEP_BACKUPS]:
        old.unlink(missing_ok=True)


def main():
    args = [arg for arg in sys.argv[1:] if arg != "--dry-run"]
    dry_run = "--dry-run" in sys.argv[1:]
    require(len(args) == 1 and args[0] in SERVERS, f"대상 서버 IP를 하나 지정하세요: {sorted(SERVERS)}")
    target = args[0]
    require(os.geteuid() == 0, "root 로 실행해야 합니다.")
    require(CFG.is_file() and not CFG.is_symlink(), f"{CFG} 를 찾을 수 없습니다.")

    lock = acquire_lock()
    try:
        if not dry_run:
            # 기다린 뒤에 설정을 읽어야 frontend 작업이 바꾼 내용 위에서 전환한다.
            wait_for_frontend()
        text = CFG.read_text()
        lines, servers, active = parse_servers(text)
        target_name, active_name = SERVERS[target], SERVERS[active]
        states = runtime_states()
        log(f"현재 활성: {active_name}({active}), 요청 대상: {target_name}({target}), 상태: {states}")

        if target == active:
            require(states.get(target_name) == "UP", f"대상 서버가 이미 활성이지만 UP 상태가 아닙니다: {states}")
            log("대상 서버가 이미 활성 서버라 전환하지 않습니다.")
            return

        require(states.get(target_name) == "MAINT", f"대기 서버가 MAINT 상태가 아닙니다: {states}")
        check_health(target)
        log(f"대상 서버 헬스 체크 성공: {target}:{APP_PORT}/health")

        candidate = build_candidate(lines, servers, active, target)
        _, _, new_active = parse_servers(candidate)
        require(new_active == target, "전환 설정 생성 결과가 올바르지 않습니다.")

        stamp = str(time.time_ns())
        temp = CFG.with_name(f".omni-backend-{stamp}.cfg")
        try:
            shutil.copy2(CFG, temp)
            temp.write_text(candidate)
            run("haproxy", "-c", "-q", "-f", str(temp))
            log("전환 설정 문법 검사 통과")
            if dry_run:
                for ip in (active, target):
                    index = servers[ip][0]
                    log(f"변경 예정: {lines[index].strip()}  ->  {candidate.splitlines()[index].strip()}")
                log("--dry-run: 설정을 바꾸지 않고 끝냅니다.")
                return

            require(CFG.read_text() == text, "설정 파일이 다른 작업에 의해 바뀌었습니다. 다시 실행하세요.")
            backup = CFG.with_name(f"{BACKUP_PREFIX}{stamp}.bak")
            shutil.copy2(CFG, backup)
            log(f"백업: {backup}")
            os.replace(temp, CFG)
        finally:
            temp.unlink(missing_ok=True)

        try:
            reload_haproxy()
            verify_switch(target_name, active_name)
        except BaseException as error:
            log(f"전환 실패, 이전 설정으로 되돌립니다: {error}")
            require(CFG.read_text() == candidate, "전환 중 설정이 외부에서 바뀌어 자동 복구할 수 없습니다. 직접 확인하세요.")
            restore = CFG.with_name(f".omni-backend-restore-{stamp}.cfg")
            shutil.copy2(backup, restore)
            os.replace(restore, CFG)
            reload_haproxy()
            verify_switch(active_name, target_name)
            log("이전 설정으로 복구했습니다.")
            raise

        prune_backups()
        log(f"트래픽 전환 완료: {active_name}({active}) -> {target_name}({target})")
    finally:
        lock.close()


if __name__ == "__main__":
    try:
        main()
    except SwitchError as error:
        log(f"실패: {error}")
        sys.exit(1)
    except Exception as error:  # noqa: BLE001 - 명령 실패 등도 Jenkins 에 실패로 알린다
        log(f"실패: {type(error).__name__}: {error}")
        sys.exit(1)
