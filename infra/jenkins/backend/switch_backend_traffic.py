#!/usr/bin/env python3
"""HAProxy에서 백엔드 서비스의 활성 서버와 예비 서버 상태를 바꾼다. (HAProxy 서버에서 root로 실행)

사용법:
    python3 switch_backend_traffic.py --service <이름> --backend <HAProxy 백엔드> --port <포트>
        --action <동작> [--target <서버 IP>] [--allow-unknown-revision] [--dry-run]

--service, --backend, --port 는 SERVICES 표의 한 줄과 모두 같아야 한다. 다르면 설정을 읽기 전에 중단한다.

동작(--action):
    switch       --target 서버를 활성으로, 다른 서버를 disabled 로 바꾼다. 이미 활성이면 상태만 확인한다.
    standby-off  예비 서버를 disabled 로 바꾼다. 배포 중인 서버가 요청을 받지 않게 할 때 쓴다.
                 바꾸기 전에 활성 서버와 두 서버의 버전을 기록한다. 버전을 확인하지 못하면 바꾸지 않고 실패한다.
                 예비 서버가 고장 났거나 revision 이 없는 구버전이면 사람이 --allow-unknown-revision 으로 실행한다.
    standby-on   예비 서버를 backup 으로 바꾼다. 활성 서버가 멈추면 자동으로 이어받는다.
                 두 서버의 /health 가 같은 버전(revision)을 알려 줄 때만 바꾼다.
    standby-restore  배포가 실패했을 때 쓴다. standby-off 때 기록한 활성 서버와 버전이 그대로일 때만
                 standby-on 과 같이 바꾼다. 다르거나 확인할 수 없으면 disabled 로 두고 실패한다.

순서:
    1. haproxy.cfg 에서 활성 서버(disabled, backup 없음)와 예비 서버를 확인한다.
    2. 요청을 받게 될 서버의 GET /health 를 확인한다. standby-* 는 활성 서버가 UP 일 때만 진행한다.
    3. server 줄의 disabled/backup 표시만 바꾼 설정을 haproxy -c 로 검사하고, 백업 후 적용해 reload 한다.
    4. Runtime API 로 두 서버의 상태를 확인한다. 실패하면 백업으로 되돌린다.

설정을 읽기 전에, frontend 작업이 점검 후 전환 전 단계에 있으면 끝날 때까지 기다린다.
--dry-run 은 3의 문법 검사까지만 하고(기다리지 않음) 설정을 바꾸지 않는다.
haproxy.cfg 를 파일 전체로 비교하는 frontend 작업과 같은 방식(설정 파일 수정 + reload)을 쓴다.
Runtime API 로만 바꾸면 frontend 작업의 reload 때 설정 파일 상태로 되돌아가기 때문이다.
"""
import argparse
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
from collections import namedtuple
from pathlib import Path

CFG = Path("/etc/haproxy/haproxy.cfg")
Service = namedtuple("Service", "backend port servers")
# 전환할 수 있는 서비스. Jenkinsfile, deploy_backend.sh 의 값과 같아야 한다. (tests/test_deploy_targets.py 에서 확인)
SERVICES = {
    "backend": Service("fastapi-server", 8000, {"192.168.0.127": "Fastapi-01", "192.168.0.128": "Fastapi-02"}),
    "search": Service("search-server", 8001, {"192.168.0.127": "Search-Primary", "192.168.0.128": "Search-Backup"}),
    "user": Service("user-server", 8002, {"192.168.0.127": "User-01", "192.168.0.128": "User-02"}),
    "product": Service("product-server", 8003, {"192.168.0.127": "Product-01", "192.168.0.128": "Product-02"}),
    "order": Service("order-server", 8004, {"192.168.0.127": "Order-01", "192.168.0.128": "Order-02"}),
    "inventory": Service("inventory-server", 8005, {"192.168.0.127": "Inventory-01", "192.168.0.128": "Inventory-02"}),
}
# server 줄의 상태와 Runtime API 에 나와야 하는 상태
ACTIVE, STANDBY, DISABLED = "active", "backup", "disabled"
RUNTIME_STATUS = {ACTIVE: "UP", STANDBY: "UP", DISABLED: "MAINT"}
ADMIN_SOCKET = "/run/haproxy/admin.sock"
LOCK_FILE = "/run/omni-backend-haproxy.lock"
# A holder may wait 180 seconds for frontend before switching.
LOCK_WAIT_SECONDS = 300
# standby-off 직전의 활성 서버와 두 서버 버전. 재부팅하면 없어지고, 없으면 standby-restore 는 실패한다.
STANDBY_RECORD = "/run/omni-backend-standby-{}.json"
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


def is_service_line(line, service):
    """이 서비스의 서버 주소가 있는 줄인지 확인한다.

    같은 서버에서 다른 포트로 실행하는 서비스(예: search-server 8001)는 제외한다.
    포트가 없거나 범위로 적혀 있으면 구분할 수 없으므로 이 서비스의 줄로 본다.
    """
    for ip in service.servers:
        for port in re.findall(rf"(?<![\d.]){re.escape(ip)}(?![\d.])(?::(\S+))?", line):
            if not port.isdigit() or int(port) == service.port:
                return True
    return False


def parse_servers(text, service):
    """서비스 백엔드의 server 줄을 찾는다. {ip: (줄 번호, 이름, 상태)}와 활성 서버 IP를 돌려준다."""
    lines = text.splitlines(True)
    inside = False
    servers = {}
    for index, line in enumerate(lines):
        tokens = line.partition("#")[0].split()
        if not tokens:
            continue
        if tokens[0] in SECTION_KEYWORDS:
            inside = tokens == ["backend", service.backend]
            continue
        if tokens[0] in ("server", "server-template") and is_service_line(line, service):
            require(inside, f"{service.backend} 밖에서 이 서비스의 서버 줄을 발견했습니다: {line.strip()}")
        if not inside:
            continue
        require(tokens[0] not in ("server-template", "default-server", "use-server"),
                f"지원하지 않는 설정입니다: {line.strip()}")
        if tokens[0] == "server":
            require(len(tokens) >= 3, f"server 줄 형식 오류: {line.strip()}")
            name, address = tokens[1], tokens[2]
            ip = address.split(":")[0]
            require(ip in service.servers and ip not in servers and address == f"{ip}:{service.port}",
                    f"예상하지 못한 server 줄입니다: {line.strip()}")
            require(name == service.servers[ip], f"서버 이름이 다릅니다: {name} (예상 {service.servers[ip]})")
            options = tokens[3:]
            require(not set(options) & {"enabled", "track", "redir", "usesrc"},
                    f"지원하지 않는 server 옵션입니다: {line.strip()}")
            marks = [option for option in options if option in (STANDBY, DISABLED)]
            require(len(marks) <= 1, f"disabled, backup 은 하나만 쓸 수 있습니다: {line.strip()}")
            servers[ip] = (index, name, marks[0] if marks else ACTIVE)
    require(set(servers) == set(service.servers),
            f"{service.backend} 에 서버 두 대가 모두 있어야 합니다: {sorted(servers)}")
    active = [ip for ip, (_, _, state) in servers.items() if state == ACTIVE]
    require(len(active) == 1, f"활성 서버(disabled, backup 없음)는 한 대여야 합니다: {active}")
    return lines, servers, active[0]


def build_candidate(lines, servers, wanted):
    """wanted({ip: 상태})와 다른 server 줄의 disabled/backup 표시만 바꾼다."""
    lines = list(lines)
    for ip, state in wanted.items():
        index, _, current = servers[ip]
        if state == current:
            continue
        raw = lines[index]
        newline = "\n" if raw.endswith("\n") else ""
        body, sep, comment = raw[: len(raw) - len(newline)].partition("#")
        if current != ACTIVE:
            body, count = re.subn(rf"[ \t]+{current}(?!\S)", "", body)
            require(count == 1, f"{current} 표시가 모호합니다: {raw.strip()}")
        if state != ACTIVE:
            stripped = body.rstrip()
            body = f"{stripped} {state}{body[len(stripped):]}"
        lines[index] = body + sep + comment + newline
    return "".join(lines)


def runtime_states(service):
    with socket.socket(socket.AF_UNIX) as sock:
        sock.settimeout(5)
        sock.connect(ADMIN_SOCKET)
        sock.sendall(b"show stat\n")
        data = b""
        while chunk := sock.recv(65536):
            data += chunk
    rows = csv.DictReader(data.decode().lstrip("# ").splitlines())
    return {row["svname"]: row["status"] for row in rows
            if row.get("pxname") == service.backend and row.get("svname") != "BACKEND"}


def check_health(ip, port, attempts=3):
    """정상이면 /health 응답을 돌려준다."""
    url = f"http://{ip}:{port}/health"
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    for attempt in range(1, attempts + 1):
        try:
            with opener.open(url, timeout=5) as response:
                body = json.loads(response.read().decode())
                if response.status == 200 and body.get("status") == "ok":
                    return body
        except Exception as error:  # noqa: BLE001 - 재시도 후 마지막에 실패 처리
            log(f"{url} 확인 실패 ({attempt}/{attempts}): {error}")
        time.sleep(2)
    raise SwitchError(f"대상 서버 헬스 체크 실패: {url}")


def read_revisions(service):
    """두 서버에서 실행 중인 버전. 확인하지 못한 서버는 None."""
    revisions = {}
    for ip in service.servers:
        try:
            revisions[ip] = check_health(ip, service.port).get("revision")
        except SwitchError as error:
            log(str(error))
            revisions[ip] = None
    log(f"실행 중인 버전: {revisions}")
    return revisions


def require_same_version(args, service, active):
    revisions = read_revisions(service)
    require(all(revisions.values()) and len(set(revisions.values())) == 1,
            f"두 서버가 같은 버전으로 정상인지 확인되지 않아 예비 서버를 켜지 않습니다: {revisions}")
    if args.action == "standby-restore":
        record = Path(STANDBY_RECORD.format(args.service))
        require(record.is_file(), "배포 전 기록이 없어 예비 서버를 켜지 않습니다.")
        saved = json.loads(record.read_text())
        now = {"active": active, "revisions": revisions}
        require(saved == now, f"배포 전과 활성 서버나 버전이 달라 예비 서버를 켜지 않습니다: 배포 전 {saved}, 현재 {now}")


def run(*args):
    subprocess.run(args, check=True, stdout=sys.stderr, stderr=sys.stderr, timeout=60)


def acquire_lock():
    handle = open(LOCK_FILE, "a")
    deadline = time.time() + LOCK_WAIT_SECONDS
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


def expected_statuses(service, states):
    return {service.servers[ip]: RUNTIME_STATUS[state] for ip, state in states.items()}


def verify_states(service, wanted):
    expected = expected_statuses(service, wanted)
    deadline = time.time() + VERIFY_SECONDS
    states = {}
    while time.time() < deadline:
        time.sleep(2)
        try:
            states = runtime_states(service)
        except OSError as error:
            log(f"Runtime API 조회 실패: {error}")
            continue
        if all(states.get(name) == status for name, status in expected.items()):
            log(f"상태 확인: {states}")
            return
    raise SwitchError(f"적용 후 상태가 예상과 다릅니다: {states} (예상 {expected})")


def reload_haproxy(path=CFG):
    run("haproxy", "-c", "-q", "-f", str(path))
    run("systemctl", "reload", "haproxy")


def prune_backups():
    backups = sorted(CFG.parent.glob(BACKUP_PREFIX + "*.bak"))
    for old in backups[:-KEEP_BACKUPS]:
        old.unlink(missing_ok=True)


def parse_args(argv):
    parser = argparse.ArgumentParser(description="HAProxy 백엔드 서비스의 활성·예비 서버 전환")
    parser.add_argument("--service", required=True, choices=sorted(SERVICES))
    parser.add_argument("--backend", required=True)
    parser.add_argument("--port", required=True, type=int)
    parser.add_argument("--action", required=True, choices=("switch", "standby-off", "standby-on", "standby-restore", "ensure-behavior-route"))
    parser.add_argument("--target")
    parser.add_argument("--allow-unknown-revision", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    service = SERVICES[args.service]
    require(args.action != "ensure-behavior-route" or args.service == "user",
            "고객 행동 수집 경로는 user 서비스에만 연결합니다.")
    require((args.backend, args.port) == (service.backend, service.port),
            f"{args.service} 서비스의 값이 아닙니다: {args.backend} {args.port} (허용 {service.backend} {service.port})")
    if args.action == "switch":
        require(args.target in service.servers, f"--target 에 대상 서버 IP를 지정하세요: {sorted(service.servers)}")
    else:
        require(args.target is None, "--target 은 switch 에서만 씁니다.")
    require(args.action == "standby-off" or not args.allow_unknown_revision,
            "--allow-unknown-revision 은 standby-off 에서만 씁니다.")
    return args, service


def ensure_behavior_route(text):
    """Add just the collector's exact path before the existing user routing rule."""
    endpoints = ("/api/v1/user/auth/behavior", "/api/v1/user/auth/delivery-addresses")
    lines = text.splitlines(True)
    rules = [index for index, line in enumerate(lines)
             if line.partition("#")[0].split() == ["use_backend", "user-server", "if", "is_user"]]
    require(len(rules) == 1, "사용자 라우팅 규칙이 하나여야 합니다.")
    index = rules[0]
    require(any(line.partition("#")[0].split() == ["use_backend", "fastapi-server", "if", "is_api"]
                for line in lines[index + 1:]), "사용자 규칙 뒤에 통합 API 라우팅이 있어야 합니다.")
    indent = lines[index][:len(lines[index]) - len(lines[index].lstrip())]
    for endpoint in endpoints:
        existing = [i for i, line in enumerate(lines) if endpoint in line.partition("#")[0].split()]
        if existing:
            require(len(existing) == 1 and existing[0] < index and
                    lines[existing[0]].split()[:3] == ["acl", "is_user", "path"],
                    "수집·배송지 경로의 기존 라우팅이 예상과 다릅니다.")
            continue
        lines.insert(index, f"{indent}acl is_user path {endpoint}\n")
        index += 1
    return "".join(lines)


def plan(args, service, servers, active, states):
    """바꿀 서버 상태를 정하고 사전 조건을 확인한다. 바꿀 것이 없으면 None."""
    standby = next(ip for ip in servers if ip != active)
    current = {ip: state for ip, (_, _, state) in servers.items()}
    names = service.servers

    if args.action == "ensure-behavior-route":
        require(states.get(names[active]) == "UP", "사용자 활성 서버가 UP 상태여야 합니다.")
        require_same_version(args, service, active)
        for ip in service.servers:
            with urllib.request.urlopen(f"http://{ip}:{service.port}/openapi.json", timeout=5) as response:
                paths = json.load(response).get("paths", {})
            require("post" in paths.get("/api/v1/user/auth/behavior", {}),
                    f"{ip}에 고객 행동 수집 API가 아직 없습니다.")
            require("get" in paths.get("/api/v1/user/auth/delivery-addresses", {}),
                    f"{ip}에 최근 배송지 조회 API가 아직 없습니다.")
        return current

    if args.action == "switch":
        if args.target == active:
            require(states.get(names[active]) == "UP", f"대상 서버가 이미 활성이지만 UP 상태가 아닙니다: {states}")
            log("대상 서버가 이미 활성 서버라 전환하지 않습니다.")
            return None
        wanted = {active: DISABLED, standby: ACTIVE}
    else:
        wanted = {active: ACTIVE, standby: DISABLED if args.action == "standby-off" else STANDBY}
        if args.action != "standby-off" or wanted != current:
            # 활성 서버가 멈춰 예비 서버가 요청을 받고 있을 때 예비 서버를 빼면 서비스가 멈춘다.
            require(states.get(names[active]) == "UP", f"활성 서버가 UP 상태가 아니라 중단합니다: {states}")
        if args.action != "standby-off":
            require_same_version(args, service, active)
        if wanted == current:
            log(f"예비 서버가 이미 {current[standby]} 상태라 바꾸지 않습니다.")
            return None

    status = RUNTIME_STATUS[current[standby]]
    if wanted[standby] != DISABLED:
        require(states.get(names[standby]) == status, f"예비 서버가 {status} 상태가 아닙니다: {states}")
        check_health(standby, service.port)
        log(f"예비 서버 헬스 체크 성공: {standby}:{service.port}/health")
    return wanted


def main(argv=None):
    args, service = parse_args(argv)
    require(os.geteuid() == 0, "root 로 실행해야 합니다.")
    require(CFG.is_file() and not CFG.is_symlink(), f"{CFG} 를 찾을 수 없습니다.")

    lock = acquire_lock()
    try:
        if not args.dry_run:
            # 기다린 뒤에 설정을 읽어야 frontend 작업이 바꾼 내용 위에서 전환한다.
            wait_for_frontend()
        record = Path(STANDBY_RECORD.format(args.service))
        if args.action == "standby-off" and not args.dry_run:
            record.unlink(missing_ok=True)  # 이전 배포의 기록으로 복구하지 않게 한다.
        text = CFG.read_text()
        lines, servers, active = parse_servers(text, service)
        states = runtime_states(service)
        log(f"{service.backend} {args.action}: 현재 활성 {service.servers[active]}({active}), "
            f"대상 {args.target or '예비 서버'}, 상태 {states}")

        if args.action == "ensure-behavior-route" and ensure_behavior_route(text) == text:
            log("고객 행동 수집 경로가 이미 사용자 서비스에 연결되어 있습니다.")
            return

        wanted = plan(args, service, servers, active, states)
        if wanted is None:
            return
        previous = {ip: state for ip, (_, _, state) in servers.items()}
        if args.action == "standby-off":
            # 버전을 모르는 채로 빼면 배포가 실패했을 때 standby-restore 로 되돌릴 수 없다.
            revisions = read_revisions(service)
            require(all(revisions.values()) or args.allow_unknown_revision,
                    f"두 서버의 버전을 확인하지 못해 예비 서버를 빼지 않습니다: {revisions}")

        candidate = ensure_behavior_route(text) if args.action == "ensure-behavior-route" else build_candidate(lines, servers, wanted)
        if args.action == "ensure-behavior-route" and candidate == text:
            log("고객 행동 수집 경로가 이미 사용자 서비스에 연결되어 있습니다.")
            return
        _, new_servers, _ = parse_servers(candidate, service)
        require({ip: state for ip, (_, _, state) in new_servers.items()} == wanted,
                "전환 설정 생성 결과가 올바르지 않습니다.")

        stamp = str(time.time_ns())
        temp = CFG.with_name(f".omni-backend-{stamp}.cfg")
        try:
            shutil.copy2(CFG, temp)
            temp.write_text(candidate)
            run("haproxy", "-c", "-q", "-f", str(temp))
            log("전환 설정 문법 검사 통과")
            if args.dry_run:
                for before, after in zip(lines, candidate.splitlines()):
                    if before.rstrip("\n") != after:
                        log(f"변경 예정: {before.strip()}  ->  {after.strip()}")
                log("--dry-run: 설정을 바꾸지 않고 끝냅니다.")
                return

            if args.action == "standby-off":
                record.write_text(json.dumps({"active": active, "revisions": revisions}))
            require(CFG.read_text() == text, "설정 파일이 다른 작업에 의해 바뀌었습니다. 다시 실행하세요.")
            backup = CFG.with_name(f"{BACKUP_PREFIX}{stamp}.bak")
            shutil.copy2(CFG, backup)
            log(f"백업: {backup}")
            os.replace(temp, CFG)
        finally:
            temp.unlink(missing_ok=True)

        try:
            reload_haproxy()
            verify_states(service, wanted)
        except BaseException as error:
            log(f"적용 실패, 이전 설정으로 되돌립니다: {error}")
            require(CFG.read_text() == candidate, "전환 중 설정이 외부에서 바뀌어 자동 복구할 수 없습니다. 직접 확인하세요.")
            restore = CFG.with_name(f".omni-backend-restore-{stamp}.cfg")
            shutil.copy2(backup, restore)
            os.replace(restore, CFG)
            reload_haproxy()
            verify_states(service, previous)
            log("이전 설정으로 복구했습니다.")
            raise

        prune_backups()
        if args.action != "standby-off":
            record.unlink(missing_ok=True)
        log(f"적용 완료: {service.backend} " + ", ".join(
            f"{service.servers[ip]} {previous[ip]} -> {state}" for ip, state in wanted.items()))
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
