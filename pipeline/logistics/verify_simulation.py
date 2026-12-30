"""시뮬레이터의 정답 파일과 MongoDB에 저장된 결과를 비교한다. 읽기만 하며, 다르면 종료 코드 1로 끝난다.

    MONGO_URI=... python pipeline/logistics/verify_simulation.py answer.json
"""
import json
import os
import sys
from collections import Counter
from pathlib import Path

EVENTS, STATES = "event_logistics_shipment_sim", "cdc_logistics_shipment_sim"


def compare(answer, events, states):
    """(항목, 정답, 저장된 값) 중 다른 것만 돌려준다. 형식이 잘못된 이벤트는 정답의 종류와 시각 형식으로 걸러 낸다."""
    valid = [row for row in events if row.get("event_type") in answer["events_by_type"] and len(row.get("event_time") or "") == 32]
    saved = {"events_by_type": dict(Counter(row["event_type"] for row in valid)),
             "events": len({row["event_id"] for row in valid}),
             "status": dict(Counter(row["status"] for row in states)), "shipments": len(states)}
    return [(name, answer[name], value) for name, value in saved.items() if value != answer[name]]


def main():
    from pymongo import MongoClient

    answer = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    database = MongoClient(os.environ["MONGO_URI"])[os.getenv("MONGO_DB", "umni")]
    run = {"simulation_run_id": answer["simulation_run_id"]}
    differences = compare(answer, list(database[EVENTS].find(run)), list(database[STATES].find(run)))
    for name, expected, saved in differences:
        print(f"다름 {name}: 정답 {expected}, 저장 {saved}")
    print("일치" if not differences else f"{len(differences)}개 항목이 다릅니다.")
    sys.exit(bool(differences))


if __name__ == "__main__":
    main()
