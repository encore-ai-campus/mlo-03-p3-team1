"""Wait for all services that read or write the LOT ledger before activation."""

import argparse
import json
import time
from urllib.error import URLError
from urllib.request import urlopen


def pending_services(hosts, ports, revision):
    pending = []
    for host in hosts:
        for port in ports:
            try:
                with urlopen(f"http://{host}:{port}/health", timeout=2) as response:
                    health = json.load(response)
                if health.get("status") == "ok" and health.get("revision") == revision:
                    continue
            except (OSError, URLError, ValueError):
                pass
            pending.append(f"{host}:{port}")
    return pending


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--revision", required=True)
    parser.add_argument("--host", action="append", required=True)
    parser.add_argument("--timeout", type=int, default=600)
    args = parser.parse_args()

    deadline = time.monotonic() + args.timeout
    while True:
        pending = pending_services(args.host, range(8000, 8006), args.revision)
        if not pending:
            print(f"All LOT-dependent backends report {args.revision}")
            return
        if time.monotonic() >= deadline:
            raise SystemExit("LOT activation blocked by outdated or unhealthy apps: " + ", ".join(pending))
        print("Waiting for LOT-dependent apps: " + ", ".join(pending), flush=True)
        time.sleep(10)


if __name__ == "__main__":
    main()
