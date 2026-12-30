# 관리자의 출고 작업 조회·맡기·상태 변경과 스위치를 처리합니다.
from sqlalchemy import Engine

from common.core.exceptions import ConflictException
from common.shipment import settings, workflow

from ..repositories import shipment_repository as repository


class ShipmentService:
    def __init__(self, engine: Engine):
        self.engine = engine

    def list(self, **filters):
        with self.engine.connect() as connection:
            return repository.find_shipments(connection, **filters)

    def claim(self, warehouse_id, admin_id):
        with self.engine.begin() as connection:
            shipment_id = workflow.claim(connection, warehouse_id, admin_id)
            return repository.find_shipment(connection, shipment_id) if shipment_id is not None else None

    def record(self, shipment_id, event_type, admin_id):
        with self.engine.begin() as connection:
            shipment = repository.find_shipment(connection, shipment_id)
            crew = settings.workers(connection).get(shipment["warehouse_id"], {}) if shipment else {}
            changed = workflow.advance(connection, shipment_id, event_type, f"ADMIN-{admin_id}",
                                       crew.get(event_type.split("_")[0]), admin_id=admin_id)
            # 이미 처리된 요청이면 조회한 뒤 더 진행됐을 수 있지만, 다음 작업에는 영향이 없다.
            status = workflow.STEPS[event_type][0] if changed else shipment["status"]
            return {"shipment_id": shipment_id, "status": status, "changed": changed}

    def settings(self):
        with self.engine.connect() as connection:
            return self._settings(connection)

    def switch(self, enabled, admin_id):
        with self.engine.begin() as connection:
            if enabled and not settings.worker_alive(connection, workflow.utc_now()):
                raise ConflictException("자동 작업자가 멈춰 있어 켤 수 없습니다. 켜면 새 주문이 피킹 대기에서 멈춥니다.",
                                        "SHIPMENT_WORKER_STOPPED")
            settings.save(connection, settings.FLOW_ENABLED, "true" if enabled else "false", admin_id)
            return self._settings(connection)

    @staticmethod
    def _settings(connection):
        change = repository.find_switch_change(connection, settings.FLOW_ENABLED) or {}
        return {
            "enabled": settings.flow_enabled(connection),
            "updated_at": change.get("updated_at"), "updated_by": change.get("updated_by"),
            "worker_running": settings.worker_alive(connection, workflow.utc_now()),
            "worker_seen_at": settings.worker_seen_at(connection),
            "minutes": settings.minutes(connection),
        }
