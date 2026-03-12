import os
import csv
import json
from datetime import datetime, timezone
import requests
#Gap
BUFFER_SECONDS = 120

def load_env_file(path):
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip())

def to_epoch_ms(ts_str):
    dt = datetime.strptime(ts_str, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
    return int(dt.timestamp() * 1000)

def post_query(url, headers, payload):
    r = requests.post(url, headers=headers, json=payload, timeout=120)
    r.raise_for_status()
    return r.json()

def build_trace_payload(start_ms, end_ms):
    return {
        "start": start_ms,
        "end": end_ms,
        "requestType": "raw",
        "variables": {},
        "compositeQuery": {
            "queries": [
                {
                    "type": "builder_query",
                    "spec": {
                        "name": "A",
                        "signal": "traces",
                        "filter": {"expression": "hasError = true"},
                        "limit": 5000,
                        "offset": 0,
                        "order": [
                            {"key": {"name": "timestamp"},"direction": "desc"}
                        ]
                    }
                }
            ]
        }
    }

def build_log_payload(start_ms, end_ms):
    return {
        "start": start_ms,
        "end": end_ms,
        "requestType": "raw",
        "variables": {},
        "compositeQuery": {
            "queries": [
                {
                    "type": "builder_query",
                    "spec": {
                        "name": "A",
                        "signal": "logs",
                        "filter": {"expression": "trace_id != '' AND span_id != ''"},
                        "limit": 5000,
                        "offset": 0,
                        "order": [
                            {"key": {"name": "timestamp"}, "direction": "desc"},
                            {"key": {"name": "id"}, "direction": "desc"}]
                    }
                }
            ]
        }
    }

def main():
    root = os.getcwd()

    load_env_file(os.path.join(root, "scripts", "signoz.env"))

    signoz_url = os.environ["SIGNOZ_URL"].rstrip("/")
    api_key = os.environ["SIGNOZ_API_KEY"]

    endpoint = f"{signoz_url}/api/v5/query_range"
    headers = {
        "Content-Type": "application/json",
        "SIGNOZ-API-KEY": api_key,
    }

    inc_path = os.path.join(root, "datasets", "incidents", "incidents.csv")
    trace_dir = os.path.join(root, "datasets", "exports", "traces")
    log_dir = os.path.join(root, "datasets", "exports", "logs")

    os.makedirs(trace_dir, exist_ok=True)
    os.makedirs(log_dir, exist_ok=True)

    with open(inc_path, newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))

    if not rows:
        print("incidents.csv is empty")
        return

    for row in rows:
        incident_id = (row.get("incident_id") or "").strip()
        start_utc = (row.get("start_utc") or "").strip()
        end_utc = (row.get("end_utc") or "").strip()

        if not incident_id or not start_utc or not end_utc:
            continue

        start_ms = to_epoch_ms(start_utc) - BUFFER_SECONDS * 1000
        end_ms = to_epoch_ms(end_utc) + BUFFER_SECONDS * 1000

        print(f"Exporting {incident_id}")

        trace_data = post_query(endpoint, headers, build_trace_payload(start_ms, end_ms))
        log_data = post_query(endpoint, headers, build_log_payload(start_ms, end_ms))

        with open(os.path.join(trace_dir, f"{incident_id}.json"), "w", encoding="utf-8") as f:
            json.dump(trace_data, f, ensure_ascii=False, indent=2)

        with open(os.path.join(log_dir, f"{incident_id}.json"), "w", encoding="utf-8") as f:
            json.dump(log_data, f, ensure_ascii=False, indent=2)

if __name__ == "__main__":
    main()