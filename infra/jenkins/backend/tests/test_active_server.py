"""Jenkinsfile 의 활성 서버 확인 코드를 그대로 꺼내 가짜 HAProxy 통계로 실행한다. 네트워크는 쓰지 않는다."""
import contextlib
import io
import os
import unittest
import urllib.request
from pathlib import Path
from unittest import mock

SOURCE = (Path(__file__).resolve().parent.parent / "Jenkinsfile").read_text(encoding="utf-8")
CODE = SOURCE.split("<<'STATS'\n", 1)[1].split("\nSTATS\n", 1)[0]
OTHER = [("nginx-server", "Nginx-01", "UP", 0), ("fastapi-server", "Fastapi-01", "MAINT", 0),
         ("fastapi-server", "Fastapi-02", "UP", 0), ("fastapi-server", "BACKEND", "UP", 0)]


def ask(service, backend, names, rows):
    text = "# pxname,svname,status,bck\n" + "".join(",".join(map(str, row)) + "\n" for row in rows)
    opener = mock.Mock()
    opener.open.side_effect = lambda *args, **kwargs: io.BytesIO(text.encode())
    env = {"DEPLOY_SERVICE": service, "HAPROXY_BACKEND": backend, "HAPROXY_STATS_URL": "http://stats",
           "BLUE_SERVER": names[0], "GREEN_SERVER": names[1]}
    out = io.StringIO()
    with mock.patch.dict(os.environ, env), mock.patch.object(urllib.request, "build_opener", return_value=opener), \
            contextlib.redirect_stdout(out):
        try:
            exec(CODE, {})
        except SystemExit as stop:
            if stop.code:
                raise RuntimeError(stop.code) from None
    return out.getvalue().strip()


class ActiveServerTest(unittest.TestCase):
    def order(self, blue, green):
        rows = OTHER + [("order-server", name, *state) for name, state in (("Order-01", blue), ("Order-02", green)) if state]
        return ask("order", "order-server", ("Order-01", "Order-02"), rows)

    def test_active_and_standby(self):
        self.assertEqual(self.order(("UP", 0), ("MAINT", 0)), "blue disabled")
        self.assertEqual(self.order(("MAINT", 0), ("UP", 0)), "green disabled")
        self.assertEqual(self.order(("UP", 0), ("UP", 1)), "blue backup")
        # 활성 서버가 멈춰 예비 서버가 이어받은 상태에서도 설정상의 활성 서버를 돌려준다.
        self.assertEqual(self.order(("UP", 1), ("DOWN", 0)), "green backup")

    def test_unexpected_state_stops(self):
        for blue, green in ((("UP", 0), ("UP", 0)), (("MAINT", 0), ("MAINT", 0)), (("UP", 0), None)):
            with self.subTest(blue=blue, green=green), self.assertRaises(RuntimeError):
                self.order(blue, green)

    def test_service_not_connected_yet(self):
        self.assertEqual(self.order(None, None), "none none")

    def test_unified_app_must_be_connected(self):
        names = ("Fastapi-01", "Fastapi-02")
        self.assertEqual(ask("backend", "fastapi-server", names, OTHER), "green disabled")
        with self.assertRaises(RuntimeError):
            ask("backend", "fastapi-server", names, OTHER[:1])

    def test_empty_stats_stops(self):
        with self.assertRaises(RuntimeError):
            ask("order", "order-server", ("Order-01", "Order-02"), [])


if __name__ == "__main__":
    unittest.main()
