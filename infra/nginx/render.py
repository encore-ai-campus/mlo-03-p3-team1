"""Render the common Nginx site without touching any live configuration."""
import argparse
import re
from pathlib import Path, PurePosixPath


def render(admin_root, legacy):
    path = PurePosixPath(admin_root)
    user = PurePosixPath("/var/www/html")
    if (not re.fullmatch(r"/[A-Za-z0-9_-]+(?:/[A-Za-z0-9_.-]+)+", admin_root)
            or ".." in path.parts or str(path) != admin_root
            or path == user or path in user.parents or user in path.parents):
        raise ValueError("Use a separate absolute document root outside /var/www/html")
    rules = {
        "keep": "# Existing combined build serves /admin until cutover.",
        "redirect": "location ~ ^/admin(?:/|$) { return 302 https://admin.omni.o-r.kr$request_uri; }",
        "block": "location ~ ^/admin(?:/|$) { return 404; }",
    }
    template = Path(__file__).with_name("omni.conf.template").read_text(encoding="utf-8")
    return template.replace("@ADMIN_ROOT@", admin_root).replace("@LEGACY_ADMIN@", rules[legacy])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--admin-root", required=True)
    parser.add_argument("--legacy", choices=["keep", "redirect", "block"], default="keep")
    args = parser.parse_args()
    print(render(args.admin_root, args.legacy), end="")
