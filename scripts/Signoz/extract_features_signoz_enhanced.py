import os
import csv
import json
import math
import statistics
from collections import defaultdict

EPS = 1e-9
SLOW_NS = int(os.environ.get("SLOW_NS", "8000000000"))

CALLEE_MAP = {
    "PaymentService": "payment",
    "ProductCatalogService": "product-catalog",
    "CheckoutService": "checkout",
    "CartService": "cart",
    "CurrencyService": "currency",
    "ShippingService": "shipping",
    "EmailService": "email",
    "FraudDetectionService": "fraud-detection",
    "RecommendationService": "recommendation",
    "ProductReviewsService": "product-reviews",
    "AdService": "ad",
    }

ERROR_HINTS = [
    "ERROR", "EXCEPTION", "UNAVAILABLE", "DEADLINE", "TIMEOUT",
    "RESPONSE_TIMEOUT", "STATUS_CODE_ERROR", " 500", " 503", " 504",
    "EHOSTUNREACH", "ENOTFOUND", "ECONN", "REFUSED", "RESET BY PEER"
]

NETWORK_HINTS = [
    "EHOSTUNREACH", "ENOTFOUND", "DNS", "NETWORK", "UNAVAILABLE",
    "REFUSED", "ECONN", "RESET BY PEER", "BROKEN PIPE"
]

TIMEOUT_HINTS = [
    "TIMEOUT", "TIMED OUT", "DEADLINE", "RESPONSE_TIMEOUT"
]

CONNECTION_HINTS = [
    "CONNECTION", "REFUSED", "RESET BY PEER", "BROKEN PIPE", "ECONN"
]

def percentile(values, p):
    if not values:
        return 0.0
    values = sorted(values)
    if len(values) == 1:
        return float(values[0])
    k = (len(values) - 1) * (p / 100.0)
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return float(values[int(k)])
    return float(values[f] * (c - k) + values[c] * (k - f))

def extract_rows(resp):
    data = resp.get("data", {})
    if isinstance(data, dict):
        inner = data.get("data", {})
        if isinstance(inner, dict):
            results = inner.get("results", [])
            if results and isinstance(results[0], dict):
                return results[0].get("rows", []) or []
        results = data.get("results", [])
        if results and isinstance(results[0], dict):
            return results[0].get("rows", []) or []
    return []

def get_trace_service(span):
    data = span.get("data", {}) if isinstance(span.get("data"), dict) else {}
    return (
        span.get("service.name")
        or span.get("serviceName")
        or span.get("service")
        or data.get("service.name")
        or data.get("serviceName")
        or data.get("service")
    )

def get_trace_name(span):
    data = span.get("data", {}) if isinstance(span.get("data"), dict) else {}
    return span.get("name") or data.get("name") or ""

def get_trace_ids(row):
    data = row.get("data", {}) if isinstance(row.get("data"), dict) else {}
    trace_id = data.get("trace_id") or data.get("traceId") or data.get("traceID") or row.get("trace_id") or row.get("traceId") or row.get("traceID")
    span_id = data.get("span_id") or data.get("spanId") or data.get("spanID") or row.get("span_id") or row.get("spanId") or row.get("spanID")
    return (
        str(trace_id) if trace_id not in (None, "") else None,
        str(span_id) if span_id not in (None, "") else None,
    )

def get_trace_duration_ns(span):
    data = span.get("data", {}) if isinstance(span.get("data"), dict) else {}
    for k in ["duration_nano", "durationNano", "duration", "duration_nanos"]:
        v = span.get(k)
        if v not in (None, ""):
            try:
                return int(v)
            except Exception:
                pass
        v = data.get(k)
        if v not in (None, ""):
            try:
                return int(v)
            except Exception:
                pass
    return 0

def is_error_span(span):
    if span.get("hasError") is True or span.get("error") is True:
        return True

    data = span.get("data", {}) if isinstance(span.get("data"), dict) else {}

    for v in [span.get("status"), data.get("status")]:
        if v not in (None, ""):
            try:
                if int(v) != 0:
                    return True
            except Exception:
                pass

    for k in ["response_status_code", "http.status_code", "statusCode", "status_code"]:
        for d in [span, data]:
            v = d.get(k)
            if v not in (None, ""):
                try:
                    if int(v) >= 500:
                        return True
                except Exception:
                    pass

    return False

def get_log_service(row):
    data = row.get("data", {}) if isinstance(row.get("data"), dict) else {}
    resources = data.get("resources_string", {}) if isinstance(data.get("resources_string"), dict) else {}

    return (
        resources.get("service.name")
        or data.get("service.name")
        or data.get("serviceName")
        or data.get("service")
    )

def get_log_text(row):
    data = row.get("data", {}) if isinstance(row.get("data"), dict) else {}
    body = data.get("body") or row.get("body") or ""
    sev = data.get("severityText") or row.get("severityText") or ""
    return f"{sev} {body}".upper()

def has_any(text, hints):
    return any(x in text for x in hints)

def infer_callee(name):
    if not name:
        return None
    for key, value in CALLEE_MAP.items():
        if key in name:
            return value
    return None

def main():
    root = os.getcwd()
    inc_path = os.path.join(root, "datasets", "incidents", "incidents.csv")
    trace_dir = os.path.join(root, "datasets", "exports", "traces")
    log_dir = os.path.join(root, "datasets", "exports", "logs")
    out_path = os.path.join(root, "datasets", "signoz_features_enhanced.csv")

    with open(inc_path, newline="", encoding="utf-8-sig") as f:
        incidents = list(csv.DictReader(f))

    rows_out = []

    for inc in incidents:
        case_id = (inc.get("incident_id") or "").strip()
        root_service = (inc.get("root_service") or "").strip()
        fault_type = (inc.get("fault_type") or "").strip()

        if not case_id or not root_service:
            continue

        trace_file = os.path.join(trace_dir, f"{case_id}.json")
        log_file = os.path.join(log_dir, f"{case_id}.json")

        if not (os.path.exists(trace_file) and os.path.exists(log_file)):
            continue

        with open(trace_file, encoding="utf-8") as f:
            trace_json = json.load(f)
        with open(log_file, encoding="utf-8") as f:
            log_json = json.load(f)

        trace_rows = extract_rows(trace_json)
        log_rows = extract_rows(log_json)

        log_total_count = defaultdict(int)
        log_error_count = defaultdict(int)
        log_network_error_count = defaultdict(int)
        log_timeout_count = defaultdict(int)
        log_connection_error_count = defaultdict(int)
        log_pairs = set()

        for row in log_rows:
            svc = get_log_service(row)
            text = get_log_text(row)
            tid, sid = get_trace_ids(row)

            if tid and sid:
                log_pairs.add((tid, sid))

            if not svc:
                continue

            log_total_count[svc] += 1
            if has_any(text, ERROR_HINTS):
                log_error_count[svc] += 1
            if has_any(text, NETWORK_HINTS):
                log_network_error_count[svc] += 1
            if has_any(text, TIMEOUT_HINTS):
                log_timeout_count[svc] += 1
            if has_any(text, CONNECTION_HINTS):
                log_connection_error_count[svc] += 1

        trace_span_count = defaultdict(int)
        trace_error_count = defaultdict(int)
        trace_slow_count = defaultdict(int)
        aligned_trace_span_count = defaultdict(int)
        trace_latency_values = defaultdict(list)

        callee_call_span_count = defaultdict(int)
        callee_error_span_count = defaultdict(int)
        callee_slow_span_count = defaultdict(int)

        for row in trace_rows:
            span = row.get("data") if isinstance(row.get("data"), dict) else row
            if not isinstance(span, dict):
                continue

            svc = get_trace_service(span)
            if not svc:
                continue

            tid, sid = get_trace_ids(row)
            name = get_trace_name(span)
            dur_ns = get_trace_duration_ns(span)
            err = is_error_span(span)
            slow = dur_ns >= SLOW_NS

            trace_span_count[svc] += 1
            trace_latency_values[svc].append(dur_ns)

            if err:
                trace_error_count[svc] += 1
            if slow:
                trace_slow_count[svc] += 1
            if tid and sid and (tid, sid) in log_pairs:
                aligned_trace_span_count[svc] += 1

            callee = infer_callee(name)
            if callee:
                callee_call_span_count[callee] += 1
                if err:
                    callee_error_span_count[callee] += 1
                if slow:
                    callee_slow_span_count[callee] += 1

        all_services = set(log_total_count) | set(trace_span_count) | set(callee_call_span_count) | {root_service}

        for svc in sorted(all_services):
            lc = log_total_count.get(svc, 0)
            le = log_error_count.get(svc, 0)
            ln = log_network_error_count.get(svc, 0)
            lt = log_timeout_count.get(svc, 0)
            lconn = log_connection_error_count.get(svc, 0)

            sc = trace_span_count.get(svc, 0)
            se = trace_error_count.get(svc, 0)
            ss = trace_slow_count.get(svc, 0)
            sa = aligned_trace_span_count.get(svc, 0)

            cc = callee_call_span_count.get(svc, 0)
            ce = callee_error_span_count.get(svc, 0)
            cs = callee_slow_span_count.get(svc, 0)

            lats = trace_latency_values.get(svc, [])
            lat_mean = float(sum(lats) / len(lats)) if lats else 0.0
            lat_max = float(max(lats)) if lats else 0.0
            lat_std = float(statistics.pstdev(lats)) if len(lats) >= 2 else 0.0
            lat_p50 = percentile(lats, 50)
            lat_p95 = percentile(lats, 95)
            lat_p99 = percentile(lats, 99)

            rows_out.append({
                "case_id": case_id,
                "system": "signoz-oteldemo",
                "service": svc,
                "root_service": root_service,
                "fault_type": fault_type,
                "is_root_cause": 1 if svc == root_service else 0,
                "v": 1 if svc == root_service else 0,

                "log_total_count": lc,
                "log_error_count": le,
                "log_error_ratio": le / (lc + EPS),
                "log_network_error_count": ln,
                "log_timeout_count": lt,
                "log_connection_error_count": lconn,

                "trace_span_count": sc,
                "trace_error_count": se,
                "trace_error_ratio": se / (sc + EPS),
                "trace_slow_count": ss,
                "trace_slow_ratio": ss / (sc + EPS),
                "aligned_trace_span_count": sa,
                "aligned_ratio": sa / (sc + EPS),

                "trace_latency_mean_nano": lat_mean,
                "trace_latency_max_nano": lat_max,
                "trace_latency_std_nano": lat_std,
                "trace_latency_p50_nano": lat_p50,
                "trace_latency_p95_nano": lat_p95,
                "trace_latency_p99_nano": lat_p99,

                "callee_call_span_count": cc,
                "callee_error_span_count": ce,
                "callee_error_ratio": ce / (cc + EPS),
                "callee_slow_span_count": cs,
                "callee_slow_ratio": cs / (cc + EPS),
            })

        print(f"{case_id}: {len(all_services)} services")

    if not rows_out:
        print("No rows produced")
        return

    with open(out_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows_out[0].keys()))
        writer.writeheader()
        writer.writerows(rows_out)

    print(f"Saved: {out_path}")

if __name__ == "__main__":
    main()