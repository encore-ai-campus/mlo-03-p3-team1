"""Stable random assignments from the shared MinIO detail image sets."""

from random import Random


def detail_image_urls(product_id):
    image_set = Random(product_id).randint(1, 100)
    prefix = f"/product-detail-images/product_{image_set:03d}_detail"
    if image_set == 1:
        return [f"{prefix}_1.png", f"{prefix}_2.png"]
    return [f"{prefix}.png"]
