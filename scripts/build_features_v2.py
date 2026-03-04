import os, json, csv
from collections import defaultdict

TID_KEYS = ["trace_id", "traceId", "traceID", "traceID", "traceID"]
SID_KEYS = ["span_id", "spanId", "spanID"]
SVC_KEYS = ["serviceName", "service", "service.name"]

def pick(d: dict, keys):
    for k in keys:
        if k in d and d[k] not in (None, ""):
            return d[k]
    return None

def pick_from_nested(d: dict):
    """Try best-effort extraction from common nested attribute containers."""
    tid = pick(d, TID_KEYS)
    sid = pick(d, SID_KEYS)
    svc = pick(d, SVC_KEYS)

    for nest_key in ["attributes", "resourceAttributes", "spanAttributes", "resource", "span"]:
        nest = d.get(nest_key)
        if isinstance(nest, dict):
            tid = tid or pick(nest, TID_KEYS)
            sid = sid or pick(nest, SID_KEYS)
            svc = svc or pick(nest, SVC_KEYS)
            if not svc and "service.name" in nest and nest["service.name"]:
                svc = nest["service.name"]

    for nest_key in ["attributes", "resourceAttributes", "spanAttributes"]:
        nest = d.get(nest_key)
        if isinstance(nest, list):
            kv = {}
            for item in nest:
                if isinstance(item, dict):
                    k = item.get("key") or item.get("name")
                    v = item.get("value")
                    if k:
                        kv[str(k)] =v
            tid = tid or kv.get("trace_id") or kv.get("traceId") or kv.get("traceID")
            sid = sid or kv.get("span_id") or kv.get("spanId") or kv.get("spanID")
            svc = svc or kv.get("service.name") or kv.get("serviceName")

    return (str(tid) if tid else None, str(sid) if sid else None, str(svc) if svc else None)

def is_error_span(d: dict) -> bool:
    if d.get("hasError") is True:
        return True
    if d.get("error") is True:
        return True
    if d.get("status") in ("STATUS_CODE_ERROR", "ERROR"):
        return True

    for k in ["response_status_code", "http.status_code", "statusCode", "status_code"]:
        v = d.get(k)
        try:
            if v is not None and int(v) >= 500:
                return True
        except Exception:
            pass

    data = d.get("data")
    if isinstance(data, dict):
        for k in ["response_status_code", "http.status_code", "statusCode", "status_code"]:
            v = data.get(k)
            try:
                if v is not None and int(v) >= 500:
                    return True
            except Exception:
                pass

    return False

def walk(obj, on_dict):
    if isinstance(obj, dict):
        on_dict(obj)
        for v in obj.values():
            walk(v, on_dict)
    elif isinstance(obj, list):
        for x in obj:
            walk(x, on_dict)

def main():
    root = os.getcwd()
    inc_path = os.path.join(root, "datasets", "incidents", "incidents.csv")
    tr_dir = os.path.join(root, "datasets", "exports", "traces")
    lg_dir = os.path.join(root, "datasets", "exports", "logs")
    out_path = os.path.join(root, "datasets", "service_features_v2.csv")

    with open(inc_path, newline="", encoding="utf-8") as f:
        incidents = list(csv.DictReader(f))

    rows_out = []

    for inc in incidents:
        inc_id = inc["incident_id"].strip()
        if not inc_id:
            continue
        root_service = inc["root_service"].strip()

        tr_file = os.path.join(tr_dir, f"{inc_id}.json")
        lg_file = os.path.join(lg_dir, f"{inc_id}.json")
        if not (os.path.exists(tr_file) and os.path.exists(lg_file)):
            print(f"[SKIP] {inc_id}: missing export json")
            continue

        tr = json.load(open(tr_file, encoding="utf-8"))
        lg = json.load(open(lg_file, encoding="utf-8"))

        log_pairs = set()
        log_cnt = defaultdict(int)

        def on_log_dict(d):
            tid, sid, svc = pick_from_nested(d)
            if svc:
                log_cnt[svc] += 1
            if tid and sid:
                log_pairs.add((tid, sid))

        walk(lg, on_log_dict)

        trace_err_cnt = defaultdict(int)
        aligned_cnt = defaultdict(int)

        def on_trace_dict(d):
            tid, sid, svc = pick_from_nested(d)
            if svc and is_error_span(d):
                trace_err_cnt[svc] += 1
            if tid and sid and svc and (tid, sid) in log_pairs:
                aligned_cnt[svc] += 1

        walk(tr, on_trace_dict)

        all_svcs = set(trace_err_cnt.keys()) | set(log_cnt.keys()) | set(aligned_cnt.keys())
        for svc in sorted(all_svcs):
            v = 1 if svc == root_service else 0
            rows_out.append({
                "incident_id": inc_id,
                "service": svc,
                "trace_error_span_count": trace_err_cnt.get(svc, 0),
                "log_count": log_cnt.get(svc, 0),
                "aligned_trace_span_count": aligned_cnt.get(svc, 0),
                "v": v,
                "root_service": root_service,
                "fault_type": inc.get("fault_type", ""),
            })

        print(f"[OK] {inc_id}: log_pairs={len(log_pairs)} aligned_services={sum(1 for x in aligned_cnt.values() if x>0)}")

    if not rows_out:
        print("[WARN] No rows produced.")
        return

    with open(out_path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows_out[0].keys()))
        w.writeheader()
        w.writerows(rows_out)

    print(f"Saved: {out_path}")

if __name__ == "__main__":
    main()