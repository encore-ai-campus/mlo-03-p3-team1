"""배포한 서버들이 같은 관리자 로그인을 인식하는지 확인한다. FastAPI 서버에서 실행한다.

    python -m scripts.check_admin_login 192.168.0.127 192.168.0.128

비밀번호는 실행한 사람이 직접 입력한다. 업무 데이터는 읽거나 바꾸지 않는다. 인증을 통과하면
입력 오류(422)가 나는 요청만 보낸다. 확인에 쓴 로그인은 끝날 때 로그아웃한다.
"""
import json
import sys
from getpass import getpass
from http.cookies import SimpleCookie
from urllib.error import HTTPError, URLError
from urllib.request import ProxyHandler, Request, build_opener

COOKIE = "omni_admin_session"
AUTH = "/api/v1/admin/auth"
LOGIN_PORTS = (8002, 8000)
# (포트, 인증을 통과하면 422인 주소)
PROTECTED = (
    (8000, "/api/v1/admin/orders?limit=0"),
    (8003, "/api/v1/admin/inquiries?limit=0"),
    (8004, "/api/v1/admin/orders?limit=0"),
    (8005, "/api/v1/admin/inventory/movements?limit=0"),
)


def send(method, url, token="", body=None):
    """(상태 코드, 새 로그인 쿠키). 연결하지 못하면 상태 코드는 0이다."""
    headers = {"X-Omni-Request": "1", "Content-Type": "application/json", "Cookie": f"{COOKIE}={token}"}
    request = Request(url, method=method, headers=headers, data=None if body is None else json.dumps(body).encode())
    try:
        # 비밀번호가 프록시를 거치지 않게 서버에 직접 연결한다.
        with build_opener(ProxyHandler({})).open(request, timeout=10) as response:
            cookie = SimpleCookie(response.headers.get("Set-Cookie", "")).get(COOKIE)
            return response.status, cookie.value if cookie else ""
    except HTTPError as error:
        return error.code, ""
    except (URLError, TimeoutError):
        return 0, ""


def check(servers, email, password, send=send, report=print):
    """모두 정상이면 True. 로그인에 실패하면 계정이 잠기지 않도록 바로 멈춘다."""
    passed = True

    def expect(name, status, expected):
        nonlocal passed
        passed &= status == expected
        report(f"{'정상' if status == expected else '실패'} {name}: {status} (기대 {expected})")

    def everywhere(token, when, session, protected):
        for server in servers:
            for port in LOGIN_PORTS:
                expect(f"{when} {server}:{port} 세션", send("GET", f"http://{server}:{port}{AUTH}/session", token)[0], session)
            for port, path in PROTECTED:
                expect(f"{when} {server}:{port} 관리자 API", send("GET", f"http://{server}:{port}{path}", token)[0], protected)

    everywhere("", "로그인 전", 401, 401)
    for server in servers:
        for port in LOGIN_PORTS:
            base = f"http://{server}:{port}{AUTH}"
            status, token = send("POST", base + "/login", body={"email": email, "password": password})
            expect(f"{server}:{port} 로그인", status, 200)
            if not token:
                return False
            try:
                everywhere(token, f"{port} 로그인 후", 200, 422)
            finally:
                expect(f"{server}:{port} 로그아웃", send("POST", base + "/logout", token, {})[0], 200)
            everywhere(token, "로그아웃 후", 401, 401)
    return passed


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    ok = check(sys.argv[1:], input("관리자 이메일: ").strip(), getpass("비밀번호: "))
    print("모두 정상입니다." if ok else "실패한 항목이 있습니다.")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
