import json


def row_from_event(value, key):
    if value is None:
        return None, None
    event = json.loads(value)
    payload = event.get("payload", event)
    op = payload["op"]
    if op not in {"r", "c", "u", "d"}:
        raise ValueError(f"Unsupported Debezium operation: {op}")
    data = payload.get("before") if op == "d" else payload.get("after")
    decoded_key = json.loads(key) if key else {}
    return op, {**decoded_key.get("payload", decoded_key), **(data or {})}


def stock_status(quantity):
    if not quantity:
        return "out"
    return "low" if quantity <= 10 else "normal"
