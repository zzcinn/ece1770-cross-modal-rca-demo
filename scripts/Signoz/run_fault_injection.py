import csv
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
#generate incidents table(create incidents and record time window)
DEFAULT_GAP_SECONDS = 20
SUPPORTED_FAULTS = {"service_down", "service_pause", "service_restart"}

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
INC_DIR = REPO_ROOT / "datasets" / "incidents"
PLAN_PATH = INC_DIR / "fault_plan.csv"
OUT_PATH = INC_DIR / "incidents.csv"

INC_HEADER = [
    "incident_id",
    "start_utc",
    "end_utc",
    "root_service",
    "fault_type",
    "notes",
    "example_trace_id",
    "example_span_id",
    "log_keywords",
]

def utc_now_str():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")

def run_cmd(cmd, check=True):
    result = subprocess.run(
        cmd,
        cwd=str(REPO_ROOT),
        text=True,
        capture_output=True,
        shell=False,
    )
    if check and result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or f"Command failed: {' '.join(cmd)}")
    return result

def ensure_dirs():
    INC_DIR.mkdir(parents=True, exist_ok=True)

def load_fault_plan():
    if not PLAN_PATH.exists():
        raise FileNotFoundError(f"Missing fault plan: {PLAN_PATH}")

    with PLAN_PATH.open("r", newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))

    if not rows:
        raise ValueError("Fault plan is empty")

    return rows

def get_compose_services():
    result = run_cmd(["docker", "compose", "ps", "--services"])
    services = [x.strip() for x in result.stdout.splitlines() if x.strip()]
    if not services:
        raise RuntimeError("No docker compose services found")
    return set(services)

def get_container_id(service_name):
    result = run_cmd(["docker", "compose", "ps", "-q", service_name])
    cid = result.stdout.strip()
    if not cid:
        raise RuntimeError(f"Cannot find container id for {service_name}")
    return cid

def validate_plan(rows, service_set):
    seen = set()

    for row in rows:
        incident_id = (row.get("incident_id") or "").strip()
        root_service = (row.get("root_service") or "").strip()
        fault_type = (row.get("fault_type") or "").strip()
        duration_raw = (row.get("duration_seconds") or "").strip()

        if not incident_id:
            raise ValueError("Empty incident_id")
        if incident_id in seen:
            raise ValueError(f"Duplicate incident_id: {incident_id}")
        seen.add(incident_id)

        if not root_service:
            raise ValueError(f"{incident_id}: empty root_service")
        if root_service not in service_set:
            raise ValueError(f"{incident_id}: service not found: {root_service}")

        if fault_type not in SUPPORTED_FAULTS:
            raise ValueError(f"{incident_id}: unsupported fault_type: {fault_type}")

        try:
            duration = int(duration_raw)
            if duration <= 0:
                raise ValueError
        except ValueError:
            raise ValueError(f"{incident_id}: duration_seconds must be a positive integer")

def reset_incidents_csv():
    with OUT_PATH.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=INC_HEADER)
        writer.writeheader()

def append_incident(incident_id, start_utc, end_utc, root_service, fault_type, notes):
    row = {
        "incident_id": incident_id,
        "start_utc": start_utc,
        "end_utc": end_utc,
        "root_service": root_service,
        "fault_type": fault_type,
        "notes": notes,
        "example_trace_id": "",
        "example_span_id": "",
        "log_keywords": "",
    }

    with OUT_PATH.open("a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=INC_HEADER)
        writer.writerow(row)

def inject_fault(service_name, fault_type, duration_seconds):
    start_utc = utc_now_str()

    if fault_type == "service_down":
        run_cmd(["docker", "compose", "stop", service_name])
        time.sleep(duration_seconds)
        run_cmd(["docker", "compose", "start", service_name])

    elif fault_type == "service_pause":
        cid = get_container_id(service_name)
        run_cmd(["docker", "pause", cid])
        time.sleep(duration_seconds)
        run_cmd(["docker", "unpause", cid])

    elif fault_type == "service_restart":
        run_cmd(["docker", "compose", "restart", service_name])
        time.sleep(duration_seconds)

    else:
        raise RuntimeError(f"Unsupported fault_type: {fault_type}")

    end_utc = utc_now_str()
    return start_utc, end_utc

def main():
    ensure_dirs()

    rows = load_fault_plan()
    service_set = get_compose_services()
    validate_plan(rows, service_set)
    reset_incidents_csv()

    total = len(rows)

    for i, row in enumerate(rows):
        incident_id = row["incident_id"].strip()
        root_service = row["root_service"].strip()
        fault_type = row["fault_type"].strip()
        duration_seconds = int(row["duration_seconds"].strip())
        notes = (row.get("notes") or "").strip()

        print(f"[{i+1}/{total}] {incident_id} {root_service} {fault_type} {duration_seconds}s")

        start_utc, end_utc = inject_fault(root_service, fault_type, duration_seconds)
        append_incident(
            incident_id=incident_id,
            start_utc=start_utc,
            end_utc=end_utc,
            root_service=root_service,
            fault_type=fault_type,
            notes=notes,
        )

        if i < total - 1:
            time.sleep(DEFAULT_GAP_SECONDS)

    print(f"Saved: {OUT_PATH}")

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("Stopped by user")
        sys.exit(1)
    except Exception as e:
        print(f"Error: {e}")
        sys.exit(1)