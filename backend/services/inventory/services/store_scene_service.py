from common.core.exceptions import NotFoundException

from ..repositories import store_scene_repository as repository
from ..schemas.store_scene import StoreScene, StoreVisitorCountResult


def _current_scene(conn, store_code):
    row = repository.read_scene(conn, store_code)
    if row is None:
        raise NotFoundException("등록된 오프라인 매장이 없습니다.")
    return row


def get_store_scene(engine, store_code):
    with engine.begin() as conn:
        row = _current_scene(conn, store_code)
    if row["size"] is not None:
        return StoreScene(size=row["size"], visitor_count=row["visitor_count"])
    if row["capacity"] < 3000:
        return StoreScene(size="small", visitor_count=3)
    if row["capacity"] < 10000:
        return StoreScene(size="medium", visitor_count=6)
    return StoreScene(size="large", visitor_count=10)


def update_store_scene(engine, store_code, scene):
    with engine.begin() as conn:
        _current_scene(conn, store_code)
        repository.save_scene(conn, store_code, scene.size, scene.visitor_count)
    return scene

def update_visitor_count_for_all(engine, visitor_count):
    with engine.begin() as conn:
        store_count = repository.save_visitor_count_for_all(conn, visitor_count)
    return StoreVisitorCountResult(store_count=store_count, visitor_count=visitor_count)
