"""Integration test against local Nginx, with a temporary prefix and loopback port."""
import http.client
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import time
import unittest

from render import render

FRONTEND = Path(__file__).resolve().parents[2] / "frontend"
USER = "www.omni.o-r.kr"
ADMIN = "admin.omni.o-r.kr"


class VirtualHosts(unittest.TestCase):
    def test_product_images_follow_deployment_color(self):
        for color, host in (("blue", "192.168.0.125"), ("green", "192.168.0.126")):
            with self.subTest(color=color):
                user, admin = render("/test/admin", "keep", color).split("\nserver {", 2)[1:]
                self.assertIn(f"proxy_pass http://{host}:9000/product-detail-images/;", user)
                self.assertNotIn("/product-detail-images/", admin)

    def test_separate_roots(self):
        for root in ("", "/", "/var/www", "/var/www/html", "/var/www/html/sub",
                     "/var/../tmp", "/site/admin;return"):
            with self.assertRaises(ValueError):
                render(root, "keep")

    def test_artifacts(self):
        user = FRONTEND / "shop" / "dist"
        admin = FRONTEND / "admin" / "dist"
        self.assertTrue((user / "shop").is_dir())
        self.assertFalse((admin / "shop").exists())
        for prefix in ("AdminLayout", "NetworkPage", "AnalyticsPage"):
            self.assertTrue(list(admin.glob(f"assets/{prefix}-*.js")))
            self.assertFalse(list(user.glob(f"assets/{prefix}-*.js")))
        self.assertTrue(list(user.glob("assets/StoreFront-*.js")))
        self.assertFalse(list(admin.glob("assets/StoreFront-*.js")))

    def test_nginx(self):
        for legacy in ("keep", "redirect", "block"):
            with self.subTest(legacy=legacy), tempfile.TemporaryDirectory(dir=Path.cwd()) as temp:
                self.run_site(Path(temp), legacy)

    def run_site(self, temp, legacy):
        nginx = os.environ.get("NGINX_BIN", "nginx")
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            port = listener.getsockname()[1]
        (temp / "logs").mkdir()
        (temp / "temp").mkdir()
        user = FRONTEND / "shop" / "dist"
        admin = FRONTEND / "admin" / "dist"
        site = render("/test/admin", legacy)
        site = site.replace("listen 80", f"listen 127.0.0.1:{port}")
        site = site.replace("/var/www/html", f'"{user.as_posix()}"')
        site = site.replace("/test/admin", f'"{admin.as_posix()}"')
        config = "worker_processes 1; events {} http {\n" + site + "\n}"
        (temp / "nginx.conf").write_text(config, encoding="utf-8")
        args = [nginx, "-p", temp.as_posix() + "/", "-c", (temp / "nginx.conf").as_posix()]
        options = dict(cwd=temp, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        result = subprocess.run([*args, "-t"], capture_output=True, **options)
        self.assertEqual(result.returncode, 0, result.stderr.decode(errors="replace"))
        server = subprocess.Popen([*args, "-g", "daemon off;"], **options)

        def request(host, path, code=200):
            client = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
            try:
                client.request("GET", path, headers={"Host": host})
                res = client.getresponse()
                data = res.read()
                self.assertEqual(res.status, code, (host, path))
                if code == 302:
                    self.assertEqual(res.getheader("Location"), f"https://{ADMIN}{path}")
                return data
            finally:
                client.close()

        try:
            for _ in range(60):
                try:
                    request(USER, "/")
                    break
                except OSError:
                    time.sleep(0.05)
            for host, root, paths in (
                (USER, user, ["/", "/server", "/?page=shop"]),
                (ADMIN, admin, ["/", "/admin", "/admin/network?facility=DC-02", "/admin/analytics"]),
            ):
                html = (root / "index.html").read_bytes()
                for path in paths:
                    self.assertEqual(request(host, path), html)
                for path in ("/api", "/api/v1/admin/example", "/assets/missing.js", "/shop/missing.png"):
                    request(host, path, 404)
                js = next(root.glob("assets/index-*.js"))
                self.assertEqual(request(host, "/assets/" + js.name), js.read_bytes())
            for path in ("/admin", "/admin/network?facility=DC-02"):
                request(USER, path, {"keep": 200, "redirect": 302, "block": 404}[legacy])
        finally:
            if server.poll() is None:
                subprocess.run([*args, "-s", "quit"], check=True, **options)
                server.wait(timeout=10)


if __name__ == "__main__":
    unittest.main()
