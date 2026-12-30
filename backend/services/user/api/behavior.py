"""Anonymous collector hosted by the existing user app; success requires broker ack."""
import json
import sys
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Response

from common.member.http import MemberRoute, token
from common.response import ok

from ..schemas.behavior import BehaviorBatch
from ..services.behavior_service import publish_events

router = APIRouter(route_class=MemberRoute, tags=["고객 행동"])


def write_events(events):
    # stdout is captured by the existing systemd journal. Never log unvalidated bodies.
    received_at = datetime.now(timezone.utc).isoformat()
    for event in events:
        record = {"kind": "customer_behavior", "received_at": received_at,
                  "stage": "kafka", "event": event.model_dump(mode="json", exclude_none=True)}
        sys.stdout.write(json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n")
    sys.stdout.flush()


@router.post("/behavior", status_code=202, dependencies=[Depends(token)])
def collect_behavior(body: BehaviorBatch, response: Response):
    events = list({str(event.event_id): event for event in body.events}.values())
    records = publish_events(events)
    try:
        write_events(events)
    except OSError:
        pass  # Kafka has acknowledged; a diagnostic log failure must not report delivery failure.
    response.headers["Cache-Control"] = "no-store"
    return ok({"accepted_event_ids": [str(event.event_id) for event in events],
               "stage": "kafka", "kafka_published": True, "records": records})
