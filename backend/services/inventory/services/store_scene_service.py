from random import randint

from common.core.exceptions import NotFoundException

from ..repositories import store_scene_repository as repository
from ..schemas.store_scene import (
    StoreRandomVisitorResult, StoreScene, StoreSceneItem, StoreSimulationStatusResult,
    StoreVisitorAssignment, StoreVisitorCountResult,
)


def _scene_values(row):
    return {
        "size": row["size"],
        "visitor_count": int(row["visitor_count"]),
        "running": bool(row["running"]),
    }


def _current_scene(conn, store_code):
    row = repository.read_scene(conn, store_code)
    if row is None:
        raise NotFoundException("등록된 오프라인 매장이 없습니다.")
    return StoreScene(**_scene_values(row))


def get_store_scene(engine, store_code):
    with engine.begin() as conn:
        return _current_scene(conn, store_code)


def list_store_scenes(engine):
    with engine.begin() as conn:
        return [
            StoreSceneItem(
                warehouse_id=row["warehouse_id"], name=row["name"], address=row["address"], **_scene_values(row),
            )
            for row in repository.list_scenes(conn)
        ]


def update_store_scene(engine, store_code, scene):
    with engine.begin() as conn:
        _current_scene(conn, store_code)
        repository.save_scene(conn, store_code, scene.size, scene.visitor_count)
        return _current_scene(conn, store_code)


def update_visitor_count_for_all(engine, visitor_count):
    with engine.begin() as conn:
        store_count = repository.save_visitor_count_for_all(conn, visitor_count)
    return StoreVisitorCountResult(store_count=store_count, visitor_count=visitor_count)


def randomize_visitor_counts(engine, ranges):
    with engine.begin() as conn:
        assignments = []
        for row in repository.list_scenes(conn):
            size = row["size"]
            bounds = getattr(ranges, size)
            assignments.append({
                "warehouse_id": row["warehouse_id"], "size": size,
                "visitor_count": randint(bounds.minimum, bounds.maximum),
            })
        repository.save_visitor_assignments(conn, assignments)
    return StoreRandomVisitorResult(assignments=[
        StoreVisitorAssignment(warehouse_id=row["warehouse_id"], visitor_count=row["visitor_count"])
        for row in assignments
    ])


def update_simulation_status(engine, store_code, running):
    with engine.begin() as conn:
        _current_scene(conn, store_code)
        repository.save_simulation_status(conn, running, store_code)
        return _current_scene(conn, store_code)


def update_simulation_status_for_all(engine, running):
    with engine.begin() as conn:
        repository.save_simulation_status(conn, running)
        store_count = repository.count_stores(conn)
    return StoreSimulationStatusResult(store_count=store_count, running=running)
