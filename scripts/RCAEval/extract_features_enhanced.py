import pandas as pd
from pathlib import Path
from tqdm import tqdm
import warnings
import sys

warnings.filterwarnings("ignore")
sys.path.append("scripts")
from load_rcaeval import RCAEvalLoader

# Find service name and aggregate by service name
def extract_service_name(column_name):
    parts = column_name.split("_")
    if len(parts) > 1:
        return parts[0]
    return column_name

def split_windows(metrics_df, inject_time):
    if inject_time:
        before_window = metrics_df[metrics_df["time"] < inject_time]
        after_window = metrics_df[metrics_df["time"] >= inject_time]
    else:
        mid_point = len(metrics_df) // 2
        before_window = metrics_df.iloc[:mid_point]
        after_window = metrics_df.iloc[mid_point:]
    return before_window, after_window

def safe_mean(df, cols):
    if len(df) == 0 or not cols:
        return 0
    return df[cols].mean().mean()

def safe_max(df, cols):
    if not cols:
        return 0
    return df[cols].max().max()

def safe_std(df, cols):
    if not cols:
        return 0
    return df[cols].std().mean()

def find_metric_cols(metrics_df, service, keywords):
    return [
        c for c in metrics_df.columns
        if service in c and any(kw in c.lower() for kw in keywords)]

# Extract feature from metrics
def extract_enhanced_metrics_features(metrics_df, inject_time, service_list):
    features = {}

    if metrics_df.empty or "time" not in metrics_df.columns:
        return {svc: {} for svc in service_list}

    before_window, after_window = split_windows(metrics_df, inject_time)

    for service in service_list:
        cpu_cols = find_metric_cols(metrics_df, service, ["cpu"])
        mem_cols = find_metric_cols(metrics_df, service, ["mem"])
        net_cols = find_metric_cols(
            metrics_df,
            service,
            ["net", "network", "receive", "transmit", "packet", "drop", "error"],)
        disk_cols = find_metric_cols(metrics_df, service, ["disk"])

        cpu_before = safe_mean(before_window, cpu_cols)
        cpu_after = safe_mean(after_window, cpu_cols)
        mem_before = safe_mean(before_window, mem_cols)
        mem_after = safe_mean(after_window, mem_cols)
        net_before = safe_mean(before_window, net_cols)
        net_after = safe_mean(after_window, net_cols)
        disk_before = safe_mean(before_window, disk_cols)
        disk_after = safe_mean(after_window, disk_cols)

        features[service] = {
            "cpu_mean": cpu_after,
            "cpu_max": safe_max(metrics_df, cpu_cols),
            "cpu_std": safe_std(metrics_df, cpu_cols),
            "cpu_change": cpu_after - cpu_before,
            "mem_mean": mem_after,
            "mem_max": safe_max(metrics_df, mem_cols),
            "mem_std": safe_std(metrics_df, mem_cols),
            "mem_change": mem_after - mem_before,
            "net_mean": net_after,
            "net_max": safe_max(metrics_df, net_cols),
            "net_std": safe_std(metrics_df, net_cols),
            "net_change": net_after - net_before,
            "disk_mean": disk_after,
            "disk_max": safe_max(metrics_df, disk_cols),
            "disk_change": disk_after - disk_before,}

    return features

# Extract feature from logs
def extract_enhanced_logs_features(logs_df, service_list):
    features = {}

    if logs_df.empty:
        return {svc: {} for svc in service_list}

    for service in service_list:
        service_logs = logs_df[logs_df["container_name"].str.contains(service, na=False)]

        error_count = 0
        if "level" in service_logs.columns:
            error_count = len(
                service_logs[
                    service_logs["level"].isin(["ERROR", "error", "FATAL", "fatal"])])

        network_error_count = 0
        timeout_count = 0
        connection_error_count = 0

        if "message" in service_logs.columns and len(service_logs) > 0:
            msg = service_logs["message"]
            pattern = (
                r"timeout|TIMEOUT|refused|reset|unreachable|UNREACHABLE|"
                r"packet.*loss|packet.*drop|ECONNREFUSED|ETIMEDOUT|EHOSTUNREACH")
            network_error_count = msg.str.contains(
                pattern, na=False, case=False, regex=True).sum()
            timeout_count = msg.str.contains(
                r"timeout", na=False, case=False, regex=True).sum()
            connection_error_count = msg.str.contains(
                r"connection", na=False, case=False, regex=True).sum()

        features[service] = {
            "log_error_count": error_count,
            "log_total_count": len(service_logs),
            "log_error_ratio": error_count / max(len(service_logs), 1),
            "log_network_error_count": network_error_count,
            "log_timeout_count": timeout_count,
            "log_connection_error_count": connection_error_count,}

    return features

# Extract trace features
def extract_enhanced_traces_features(traces_df, service_list):
    features = {}

    if traces_df.empty:
        return {svc: {} for svc in service_list}

    for service in service_list:
        service_traces = pd.DataFrame()

        if "serviceName" in traces_df.columns:
            service_traces = traces_df[traces_df["serviceName"] == service]
        elif "service_name" in traces_df.columns:
            service_traces = traces_df[traces_df["service_name"] == service]
        elif "service" in traces_df.columns:
            service_traces = traces_df[traces_df["service"] == service]

        error_count = 0
        if "error" in service_traces.columns:
            error_count = service_traces["error"].sum()
        elif "status" in service_traces.columns:
            error_count = len(service_traces[service_traces["status"] == "ERROR"])

        latency_mean = 0
        latency_p50 = 0
        latency_p95 = 0
        latency_p99 = 0
        latency_std = 0

        if "duration" in service_traces.columns and len(service_traces) > 0:
            latency_mean = service_traces["duration"].mean()
            latency_p50 = service_traces["duration"].quantile(0.50)
            latency_p95 = service_traces["duration"].quantile(0.95)
            latency_p99 = service_traces["duration"].quantile(0.99)
            latency_std = service_traces["duration"].std()

        features[service] = {
            "trace_error_count": error_count,
            "trace_span_count": len(service_traces),
            "trace_error_ratio": error_count / max(len(service_traces), 1),
            "trace_latency_mean": latency_mean,
            "trace_latency_p50": latency_p50,
            "trace_latency_p95": latency_p95,
            "trace_latency_p99": latency_p99,
            "trace_latency_std": latency_std,}

    return features

# Assemble
def extract_all_features_enhanced(case_info, loader):
    metrics_df = loader.load_metrics(case_info)
    logs_df = loader.load_logs(case_info)
    traces_df = loader.load_traces(case_info)
    inject_time = loader.get_inject_time(case_info)

    service_set = set()
    if not metrics_df.empty:
        for col in metrics_df.columns:
            if col != "time":
                service_set.add(extract_service_name(col))

    service_list = sorted(service_set)

    metrics_features = extract_enhanced_metrics_features(metrics_df, inject_time, service_list)
    logs_features = extract_enhanced_logs_features(logs_df, service_list)
    traces_features = extract_enhanced_traces_features(traces_df, service_list)

    all_features = []
    for service in service_list:
        feature_dict = {
            "case_id": f"{case_info['system']}__{case_info['case_name']}",
            "system": case_info["system"],
            "service": service,
            "is_root_cause": 1 if service == case_info["root_cause"] else 0,
            "fault_type": case_info["fault_type"],}

        feature_dict.update(metrics_features.get(service, {}))
        feature_dict.update(logs_features.get(service, {}))
        feature_dict.update(traces_features.get(service, {}))

        all_features.append(feature_dict)

    return all_features

if __name__ == "__main__":
    loader = RCAEvalLoader()
    all_cases = loader.get_all_cases()

    print(f"Extracting features from {len(all_cases)} cases...")

    all_features = []
    for case_info in tqdm(all_cases, desc="Processing"):
        try:
            case_features = extract_all_features_enhanced(case_info, loader)
            all_features.extend(case_features)
        except Exception:
            continue

    features_df = pd.DataFrame(all_features)

    print(f"\nDone, Extracted {len(features_df.columns)} features from {len(features_df)} samples")

    output_path = Path("datasets/rcaeval_features_enhanced.csv")
    features_df.to_csv(output_path, index=False)

    print(f"✓ Saved to {output_path}")