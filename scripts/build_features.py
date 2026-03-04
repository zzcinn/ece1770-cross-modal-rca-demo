import os, json, csv
from collections import defaultdict

def main():
    root = os.getcwd()
    inc_path = os.path.join(root, "datasets", "incidents", "incidents.csv")
    tr_dir = os.path.join(root, "datasets", "exports", "traces")
    lg_dir = os.path.join(root, "datasets", "exports", "logs")
    out_path = os.path.join(root, "datasets", "service_features_v1.csv")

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

        trace_cnt = defaultdict(int)
        log_cnt = defaultdict(int)
        aligned_cnt = defaultdict(int)

        def walk_tr(obj):
            if isinstance(obj, dict):
                svc = obj.get("serviceName") or obj.get("service.name") or obj.get("service")
                has_error = obj.get("hasError") or obj.get("error") or (obj.get("status") == "STATUS_CODE_ERROR")
                tid = obj.get("traceID") or obj.get("trace_id") or obj.get("traceId")
                sid = obj.get("spanID") or obj.get("span_id") or obj.get("spanId")
                if svc and has_error:
                    trace_cnt[str(svc)] +=1
                if tid and sid and svc:
                    obj["_tid"] = str(tid)
                    obj["_sid"] = str(sid)
                    obj["_svc"] = str(svc)
                for v in obj.values():
                    walk_tr(v)
            elif isinstance(obj, list):
                for x in obj:
                    walk_tr(x)

        walk_tr(tr)

        log_index = defaultdict(set)
        def walk_lg(obj):
            if isinstance(obj, dict):
                svc = obj.get("serviceName") or obj.get("service.name") or obj.get("service")
                tid = obj.get("trace_id") or obj.get("traceID") or obj.get("traceId")
                sid = obj.get("span_id") or obj.get("spanID") or obj.get("spanId")
                if svc:
                    log_cnt[str(svc)] += 1
                if tid and sid and svc:
                    log_index[(str(tid), str(sid))].add(str(svc))
                for v in obj.values():
                    walk_lg(v)
            elif isinstance(obj, list):
                for x in obj:
                    walk_lg(x)

        walk_lg(lg)

        def walk_align(obj):
            if isinstance(obj, dict):
                tid = obj.get("_tid"); sid = obj.get("_sid"); svc = obj.get("_svc")
                if tid and sid and svc and (tid, sid) in log_index:
                    aligned_cnt[str(svc)] += 1
                for v in obj.values():
                    walk_align(v)
            elif isinstance(obj, list):
                for x in obj:
                    walk_align(x)

        walk_align(tr)

        all_svcs = set(trace_cnt.keys()) | set(log_cnt.keys())
        for svc in sorted(all_svcs):
            v = 1 if svc == root_service else 0  # label uses v
            rows_out.append({
                "incident_id": inc_id,
                "service": svc,
                "trace_error_span_count": trace_cnt.get(svc, 0),
                "log_count": log_cnt.get(svc, 0),
                "aligned_trace_span_count": aligned_cnt.get(svc, 0),
                "v": v,
                "root_service": root_service,
                "fault_type": inc.get("fault_type", ""),
            })

    if not rows_out:
        print("[WARN] No rows produced. Check exports JSON and incidents.csv time windows.")
        return

    with open(out_path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows_out[0].keys()))
        w.writeheader()
        w.writerows(rows_out)

    print(f"Saved: {out_path}")

if __name__ == "__main__":
    main()