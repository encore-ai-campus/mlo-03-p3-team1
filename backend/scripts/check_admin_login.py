"""배포한 서버들이 같은 관리자 로그인을 인식하는지 확인한다. FastAPI 서버에서 실행한다.

    python -m scripts.check_admin_login 0 10000

숫자는 포트에 더할 값이다. 0은 이 서버(8000, 8002, ...), 10000은 다른 서버로 연결한 SSH 터널(18000, 18002, ...)이다.
비밀번호와 로그인 쿠키가 암호화되지 않은 채 서버 밖으로 나가지 않도록 127.0.0.1에만 접속한다.
비밀번호는 실행한 사람이 직접 입력한다. 업무 데이터는 읽거나 바꾸지 않는다. 인증을 통과하면
입력 오류(422)가 나는 요청만 보낸다. 확인에 쓴 로그인은 끝날 때 로그아웃한다.
점검 전용 계정을 쓰고, 끝나면 중간에 멈췄더라도 manage_admin disable로 남은 로그인까지 정리한다.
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
    """(상태 코드, 새 로그인 쿠키, 응답 data). 연결하지 못하면 상태 코드는 0이다."""
    headers = {"X-Omni-Request": "1", "Content-Type": "application/json", "Cookie": f"{COOKIE}={token}"}
    request = Request(url, method=method, headers=headers, data=None if body is None else json.dumps(body).encode())
    try:
        # 비밀번호가 프록시를 거치지 않게 서버에 직접 연결한다.
        with build_opener(ProxyHandler({})).open(request, timeout=10) as response:
            cookie = SimpleCookie(response.headers.get("Set-Cookie", "")).get(COOKIE)
            data = json.loads(response.read() or b"{}").get("data")
            return response.status, cookie.value if cookie else "", data
    except HTTPError as error:
        return error.code, "", None
    except (URLError, TimeoutError, ValueError):
        return 0, "", None


def check(offsets, email, password, send=send, report=print):
    """모두 정상이면 True. 로그인에 실패하면 계정이 잠기지 않도록 바로 멈춘다."""
    passed = True

    def expect(name, status, expected):
        nonlocal passed
        passed &= status == expected
        report(f"{'정상' if status == expected else '실패'} {name}: {status} (기대 {expected})")

    def expect_admin(name, data):
        # 관리자 화면은 이 값이 없으면 같은 관리자인지, 언제 만료되는지 알 수 없어 화면을 가린다.
        nonlocal passed
        found = isinstance(data, dict) and all(data.get(key) for key in ("admin_id", "name", "expires_in"))
        passed &= found
        report(f"{'정상' if found else '실패'} {name}: 관리자 번호·이름·남은 시간 {'있음' if found else '없음'}")

    def everywhere(token, when, session, protected):
        for offset in offsets:
            for port in (offset + port for port in LOGIN_PORTS):
                status, _, data = send("GET", f"http://127.0.0.1:{port}{AUTH}/session", token)
                expect(f"{when} {port} 세션", status, session)
                if session == 200:
                    expect_admin(f"{when} {port} 세션", data)
            for port, path in PROTECTED:
                expect(f"{when} {offset + port} 관리자 API", send("GET", f"http://127.0.0.1:{offset + port}{path}", token)[0], protected)

    everywhere("", "로그인 전", 401, 401)
    for offset in offsets:
        for port in (offset + port for port in LOGIN_PORTS):
            base = f"http://127.0.0.1:{port}{AUTH}"
            status, token, data = send("POST", base + "/login", body={"email": email, "password": password})
            expect(f"{port} 로그인", status, 200)
            if token:
                expect_admin(f"{port} 로그인", data)
            if not token:
                return False
            try:
                everywhere(token, f"{port} 로그인 후", 200, 422)
            finally:
                expect(f"{port} 로그아웃", send("POST", base + "/logout", token, {})[0], 200)
            everywhere(token, "로그아웃 후", 401, 401)
    return passed


def main():
    offsets = sys.argv[1:]
    if not offsets or not all(value.isdecimal() for value in offsets):
        sys.exit(f"서버 주소 대신 포트에 더할 숫자를 넣으세요.\n\n{__doc__}")
    ok = check([int(value) for value in offsets], input("관리자 이메일: ").strip(), getpass("비밀번호: "))
    print("모두 정상입니다." if ok else "실패한 항목이 있습니다.")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
