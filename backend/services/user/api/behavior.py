"""Anonymous collector, hosted by the existing user app; Kafka is a later stage."""
import json
import sys
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Response

from common.core.exceptions import AppException
from common.member.http import MemberRoute, token
from common.response import ok

from ..schemas.behavior import BehaviorBatch

router = APIRouter(route_class=MemberRoute, tags=["고객 행동"])


class CollectionUnavailable(AppException):
    status_code = 503
    code = "BEHAVIOR_LOG_UNAVAILABLE"


def write_events(events):
    # stdout is captured by the existing systemd journal. Never log unvalidated bodies.
    received_at = datetime.now(timezone.utc).isoformat()
    for event in events:
        record = {"kind": "customer_behavior", "received_at": received_at,
                  "stage": "application_log", "event": event.model_dump(mode="json", exclude_none=True)}
        sys.stdout.write(json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n")
    sys.stdout.flush()


@router.post("/behavior", status_code=202, dependencies=[Depends(token)])
def collect_behavior(body: BehaviorBatch, response: Response):
    events = list({str(event.event_id): event for event in body.events}.values())
    try:
        write_events(events)
    except OSError:
        raise CollectionUnavailable("행동 수집을 잠시 사용할 수 없습니다.") from None
    response.headers["Cache-Control"] = "no-store"
    return ok({"accepted_event_ids": [str(event.event_id) for event in events],
               "stage": "application_log", "kafka_published": False})
