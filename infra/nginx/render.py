"""Render the common Nginx site without touching any live configuration."""
import argparse
import re
from pathlib import Path, PurePosixPath


MINIO_HOSTS = {"blue": "192.168.0.125", "green": "192.168.0.126"}


def render(admin_root, legacy, color=None):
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
    image_route = "location ^~ /product-detail-images/ { return 404; }"
    if color:
        image_route = f"""location ^~ /product-detail-images/ {{
        limit_except GET {{ deny all; }}
        proxy_pass_request_headers off;
        proxy_pass_request_body off;
        proxy_pass http://{MINIO_HOSTS[color]}:9000/product-detail-images/;
    }}"""
    return (template.replace("@ADMIN_ROOT@", admin_root)
            .replace("@LEGACY_ADMIN@", rules[legacy])
            .replace("@PRODUCT_DETAIL_IMAGES@", image_route))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--admin-root", required=True)
    parser.add_argument("--legacy", choices=["keep", "redirect", "block"], default="keep")
    parser.add_argument("--color", choices=MINIO_HOSTS)
    args = parser.parse_args()
    print(render(args.admin_root, args.legacy, args.color), end="")
