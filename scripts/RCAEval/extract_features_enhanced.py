import pandas as pd
import numpy as np
from pathlib import Path
from tqdm import tqdm
import warnings
warnings.filterwarnings('ignore')

import sys
sys.path.append('scripts')
from load_rcaeval import RCAEvalLoader

#Find service name and aggegarate by service name
def extract_service_name(column_name):
    parts = column_name.split('_')
    if len(parts) > 1:
        return parts[0]
    return column_name

#Extract feature from metrics
def extract_enhanced_metrics_features(metrics_df, inject_time, service_list):
    features = {}
    
    if metrics_df.empty or 'time' not in metrics_df.columns:
        return {svc: {} for svc in service_list}
    #compare value changes before/after incident window
    if inject_time:
        before_window = metrics_df[metrics_df['time'] < inject_time]
        after_window = metrics_df[metrics_df['time'] >= inject_time]
    else:
        mid_point = len(metrics_df) // 2
        before_window = metrics_df.iloc[:mid_point]
        after_window = metrics_df.iloc[mid_point:]
    #find corresponding  columns for each srvice
    for service in service_list:
        cpu_cols = [c for c in metrics_df.columns if service in c and 'cpu' in c.lower()]
        mem_cols = [c for c in metrics_df.columns if service in c and 'mem' in c.lower()]
        
        net_cols = [c for c in metrics_df.columns if service in c and any(
            kw in c.lower() for kw in ['net', 'network', 'receive', 'transmit', 'packet', 'drop', 'error']
        )]
        
        disk_cols = [c for c in metrics_df.columns if service in c and 'disk' in c.lower()]
        
        cpu_before = before_window[cpu_cols].mean().mean() if len(before_window) > 0 and cpu_cols else 0
        cpu_after = after_window[cpu_cols].mean().mean() if len(after_window) > 0 and cpu_cols else 0
        cpu_max = metrics_df[cpu_cols].max().max() if cpu_cols else 0
        cpu_std = metrics_df[cpu_cols].std().mean() if cpu_cols else 0
        cpu_change = cpu_after - cpu_before
        
        mem_before = before_window[mem_cols].mean().mean() if len(before_window) > 0 and mem_cols else 0
        mem_after = after_window[mem_cols].mean().mean() if len(after_window) > 0 and mem_cols else 0
        mem_max = metrics_df[mem_cols].max().max() if mem_cols else 0
        mem_std = metrics_df[mem_cols].std().mean() if mem_cols else 0
        mem_change = mem_after - mem_before
        
        net_before = before_window[net_cols].mean().mean() if len(before_window) > 0 and net_cols else 0
        net_after = after_window[net_cols].mean().mean() if len(after_window) > 0 and net_cols else 0
        net_max = metrics_df[net_cols].max().max() if net_cols else 0
        net_std = metrics_df[net_cols].std().mean() if net_cols else 0
        net_change = net_after - net_before
        
        disk_before = before_window[disk_cols].mean().mean() if len(before_window) > 0 and disk_cols else 0
        disk_after = after_window[disk_cols].mean().mean() if len(after_window) > 0 and disk_cols else 0
        disk_max = metrics_df[disk_cols].max().max() if disk_cols else 0
        disk_change = disk_after - disk_before
        
        features[service] = {
            'cpu_mean': cpu_after,
            'cpu_max': cpu_max,
            'cpu_std': cpu_std,
            'cpu_change': cpu_change,
            'mem_mean': mem_after,
            'mem_max': mem_max,
            'mem_std': mem_std,
            'mem_change': mem_change,
            'net_mean': net_after,
            'net_max': net_max,
            'net_std': net_std,
            'net_change': net_change,
            'disk_mean': disk_after,
            'disk_max': disk_max,
            'disk_change': disk_change,
        }
    
    return features
#Extract feature from logs
def extract_enhanced_logs_features(logs_df, service_list):
    features = {}
    
    if logs_df.empty:
        return {svc: {} for svc in service_list}
    #filter logs by service name
    for service in service_list:
        service_logs = logs_df[logs_df['container_name'].str.contains(service, na=False)]
        #find error#
        error_count = 0
        if 'level' in service_logs.columns:
            error_count = len(service_logs[service_logs['level'].isin(['ERROR', 'error', 'FATAL', 'fatal'])])
        
        network_error_count = 0
        timeout_count = 0
        connection_error_count = 0
        #keywords
        if 'message' in service_logs.columns and len(service_logs) > 0:
            msg = service_logs['message']
            pattern = r'timeout|TIMEOUT|refused|reset|unreachable|UNREACHABLE|packet.*loss|packet.*drop|ECONNREFUSED|ETIMEDOUT|EHOSTUNREACH'
            network_error_count = msg.str.contains(pattern, na=False, case=False, regex=True).sum()
            timeout_count = msg.str.contains(r'timeout', na=False, case=False, regex=True).sum()
            connection_error_count = msg.str.contains(r'connection', na=False, case=False, regex=True).sum()
        
        features[service] = {
            'log_error_count': error_count,
            'log_total_count': len(service_logs),
            'log_error_ratio': error_count / max(len(service_logs), 1),
            'log_network_error_count': network_error_count,
            'log_timeout_count': timeout_count,
            'log_connection_error_count': connection_error_count,
        }
    
    return features
#Extract trace features
def extract_enhanced_traces_features(traces_df, service_list):
    features = {}
    
    if traces_df.empty:
        return {svc: {} for svc in service_list}
    
    for service in service_list:
        service_traces = pd.DataFrame()
        #filter span and trace by service name
        if 'serviceName' in traces_df.columns:
            service_traces = traces_df[traces_df['serviceName'] == service]
        elif 'service_name' in traces_df.columns:
            service_traces = traces_df[traces_df['service_name'] == service]
        elif 'service' in traces_df.columns:
            service_traces = traces_df[traces_df['service'] == service]
        #find error#
        error_count = 0
        if 'error' in service_traces.columns:
            error_count = service_traces['error'].sum()
        elif 'status' in service_traces.columns:
            error_count = len(service_traces[service_traces['status'] == 'ERROR'])
        
        latency_mean = 0
        latency_p50 = 0
        latency_p95 = 0
        latency_p99 = 0
        latency_std = 0
        #latency
        if 'duration' in service_traces.columns and len(service_traces) > 0:
            latency_mean = service_traces['duration'].mean()
            latency_p50 = service_traces['duration'].quantile(0.50)
            latency_p95 = service_traces['duration'].quantile(0.95)
            latency_p99 = service_traces['duration'].quantile(0.99)
            latency_std = service_traces['duration'].std()
        
        features[service] = {
            'trace_error_count': error_count,
            'trace_span_count': len(service_traces),
            'trace_error_ratio': error_count / max(len(service_traces), 1),
            'trace_latency_mean': latency_mean,
            'trace_latency_p50': latency_p50,
            'trace_latency_p95': latency_p95,
            'trace_latency_p99': latency_p99,
            'trace_latency_std': latency_std,
        }
    
    return features
#Assemble
def extract_all_features_enhanced(case_info, loader):
    #read original input
    metrics_df = loader.load_metrics(case_info)
    logs_df = loader.load_logs(case_info)
    traces_df = loader.load_traces(case_info)
    inject_time = loader.get_inject_time(case_info)
    #determine service names
    service_set = set()
    if not metrics_df.empty:
        for col in metrics_df.columns:
            if col != 'time':
                svc = extract_service_name(col)
                service_set.add(svc)
    
    service_list = sorted(service_set)
    
    metrics_features = extract_enhanced_metrics_features(metrics_df, inject_time, service_list)
    logs_features = extract_enhanced_logs_features(logs_df, service_list)
    traces_features = extract_enhanced_traces_features(traces_df, service_list)
    #update table for each services and reture a list
    all_features = []
    for service in service_list:
        feature_dict = {
            'case_id': f"{case_info['system']}__{case_info['case_name']}",
            'system': case_info['system'],
            'service': service,
            'is_root_cause': 1 if service == case_info['root_cause'] else 0,
            'fault_type': case_info['fault_type'],
        }
        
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
        except Exception as e:
            continue
    
    features_df = pd.DataFrame(all_features)
    
    print(f"\nDone, Extracted {len(features_df.columns)} features from {len(features_df)} samples")
    
    output_path = Path("datasets/rcaeval_features_enhanced.csv")
    features_df.to_csv(output_path, index=False)
    
    print(f"✓ Saved to {output_path}")