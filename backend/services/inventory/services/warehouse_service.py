from common.core.exceptions import NotFoundException

from ..repositories import warehouse_repository as repo


def status(row):
    if row["stock"] * 100 < row["capacity"] * 20:
        return "재고 부족"
    if row["stock"] * 100 >= row["capacity"] * 90:
        return "재고 과잉"
    return "배송 지연" if row["delayed"] else "정상"


class WarehouseService:
    def __init__(self, engine):
        self.engine = engine

    def warehouses(self):
        with self.engine.begin() as conn:
            return [dict(row, status=status(row)) for row in repo.warehouses(conn)]

    def products(self, keyword):
        with self.engine.begin() as conn:
            return repo.search_products(conn, keyword.strip())

    def product_totals(self, product_ids):
        with self.engine.begin() as conn:
            return repo.product_totals(conn, product_ids)

    def distribution(self, product_id):
        with self.engine.begin() as conn:
            product = repo.product(conn, product_id)
            if not product:
                raise NotFoundException("상품을 찾을 수 없습니다.")
            return dict(product, allocations=repo.allocations(conn, product_id))

    def items(self, warehouse_id):
        with self.engine.begin() as conn:
            if not repo.exists(conn, warehouse_id):
                raise NotFoundException("거점을 찾을 수 없습니다.")
            return repo.items(conn, warehouse_id)
