import os, json, csv, time
from datetime import datetime, timezone
import requests

SIGNOZ_URL = os.environ["SIGNOZ_URL"].rstrip("/")
API_KEY = os.environ["SIGNOZ_API_KEY"]
ENDPOINT = f"{SIGNOZ_URL}/api/v5/query_range"

HEADERS = {
    "Content-Type": "application/json",
    "SIGNOZ-API-KEY": API_KEY,
}

BUFFER_SECONDS = 120  

def to_epoch_ms_utc(ts_str: str) -> int:
    dt = datetime.strptime(ts_str, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
    return int(dt.timestamp() * 1000)

def post_query(payload: dict) -> dict:
    r = requests.post(ENDPOINT, headers=HEADERS, json=payload, timeout=60)
    r.raise_for_status()
    return r.json()

def build_trace_payload(start_ms: int, end_ms: int) -> dict:
    return {
        "start": start_ms,
        "end": end_ms,
        "requestType": "raw",
        "variables": {},
        "compositeQuery": {
            "queries": [{
                "type": "builder_query",
                "spec": {
                    "name": "A",
                    "signal": "traces",
                    "filter": {"expression": "hasError = true"},
                    "limit": 5000,
                    "offset": 0,
                    "order": [{"key": {"name": "timestamp"}, "direction": "desc"}]
                }
            }]
        }
    }

def build_log_payload(start_ms: int, end_ms: int) -> dict:
    return {
        "start": start_ms,
        "end": end_ms,
        "requestType": "raw",
        "variables": {},
        "compositeQuery": {
            "queries": [{
                "type": "builder_query",
                "spec": {
                    "name": "A",
                    "signal": "logs",
                    "filter": {"expression": "trace_id != '' AND span_id != ''"},
                    "limit": 5000,
                    "offset": 0,
                    "order": [
                        {"key": {"name": "timestamp"}, "direction": "desc"},
                        {"key": {"name": "id"}, "direction": "desc"}
                    ]
                }
            }]
        }
    }

def main():
    repo_root = os.getcwd()
    inc_path = os.path.join(repo_root, "datasets", "incidents", "incidents.csv")
    out_tr = os.path.join(repo_root, "datasets", "exports", "traces")
    out_lg = os.path.join(repo_root, "datasets", "exports", "logs")
    os.makedirs(out_tr, exist_ok=True)
    os.makedirs(out_lg, exist_ok=True)

    with open(inc_path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    for row in rows:
        inc = row["incident_id"].strip()
        if not inc:
            continue
        start_utc = row["start_utc"].strip()
        end_utc = row["end_utc"].strip()
        if not start_utc or not end_utc:
            print(f"[SKIP] {inc}: missing start_utc/end_utc")
            continue

        s_ms = to_epoch_ms_utc(start_utc) - BUFFER_SECONDS * 1000
        e_ms = to_epoch_ms_utc(end_utc) + BUFFER_SECONDS * 1000
        print(f"[EXPORT] {inc}: {start_utc} -> {end_utc} (buffer +/-{BUFFER_SECONDS}s)")

        tr = post_query(build_trace_payload(s_ms, e_ms))
        lg = post_query(build_log_payload(s_ms, e_ms))

        with open(os.path.join(out_tr, f"{inc}.json"), "w", encoding="utf-8") as ftr:
            json.dump(tr, ftr, ensure_ascii=False)
        with open(os.path.join(out_lg, f"{inc}.json"), "w", encoding="utf-8") as flg:
            json.dump(lg, flg, ensure_ascii=False)

        time.sleep(1)

    print("Done.")

if __name__ == "__main__":
    main()