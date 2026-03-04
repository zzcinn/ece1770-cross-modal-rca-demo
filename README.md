# ECE1770 Cross-Modal RCA Demo (Logs + Traces) — SigNoz + OTel Demo

This repository is for the UofT ECE1770 course project: **Cross-Modal Root Cause Analysis (RCA) for Microservices**.  
Goal: in a controllable microservice testbed, we create **labeled incidents (ground truth)** via **fault injection**, export **logs/traces** from SigNoz, perform a minimal **trace-log alignment** using a `(trace_id, span_id)` join, and generate **service-level feature tables** (label column is `v`) as preparation for learning log/trace fusion weights with a lightweight model (e.g., logistic regression).

> Observability platform: **SigNoz**  
> Testbed: **OpenTelemetry Demo** (docker compose)  

---

## 0. Environment and Ports

- OpenTelemetry Demo entry (frontend-proxy / Envoy)  
  `http://localhost:8080`  
  Load generator page: `http://localhost:8080/loadgen`

- SigNoz UI  
  `http://localhost:3302`  
  (3302 is mapped to SigNoz internal 8080)

---

## What Completed So Far

### Phase / Week 1: Trace-Log Correlation (Done)
- We implemented trace-log correlation on selected paths (e.g., `frontend` `/api/checkout`):
  a lightweight logger injects `trace_id` / `span_id` into log attributes within the active span context.
- In SigNoz:
  - In the Trace view, selecting a span can show related Logs under **Related Signals** (for some spans)
  - In Logs Explorer, you can precisely query logs by `trace_id` / `span_id`

> Note: not every span will automatically have logs. Only spans where the code path actually emits OTel logs and includes `span_id` will show logs under Related Signals.

### Week 2: Export Logs/Traces via SigNoz API (Done)
- SigNoz API used: `POST /api/v5/query_range`
- Authentication header: `SIGNOZ-API-KEY`
- Exported per incident window:
  - Traces: error spans (`hasError = true`)
  - Logs: alignable logs only (`trace_id != '' AND span_id != ''`)

### Week 3: Minimal Alignment + Service-Level Feature Tables (Done)
- Join key: `(trace_id, span_id)`
- Output features:
  - `trace_error_span_count`
  - `log_count`
  - `aligned_trace_span_count`
- Label column: **`v`** (`v=1` for the ground-truth root service, `v=0` otherwise)
- Outputs: `datasets/service_features_v1.csv`, `datasets/service_features_v2.csv` 

---

## Prerequisite Setup (How to do the 3 required steps)

Before running the export + feature pipeline, you must:
1) start **SigNoz** and **OpenTelemetry Demo**,
2) set `SIGNOZ_URL` and `SIGNOZ_API_KEY`,
3) prepare `datasets/incidents/incidents.csv`.

---

### Start SigNoz + OpenTelemetry Demo, and Perpare Data

> Run these commands from the repo root.

```powershell
cd signoz\deploy\docker
docker compose up -d
docker compose ps

#Go back to the repo root

docker compose up -d
docker compose ps

#Create API key in Signoz
$env:SIGNOZ_URL="http://localhost:3302"
$env:SIGNOZ_API_KEY="<PASTE_YOUR_SIGNOZ_API_KEY_HERE>"

echo $env:SIGNOZ_URL
echo $env:SIGNOZ_API_KEY

#cd to the repo root
mkdir datasets\incidents -Force
notepad datasets\incidents\incidents.csv
#Manmually input information, here is a template(edut times to match your run)
#incident_id,start_utc,end_utc,root_service,fault_type,notes,example_trace_id,example_span_id,log_keywords
#inc001,2026-03-03 21:38:00,2026-03-03 21:42:00,checkout,service_down,Stop checkout for 60s,,,POST /api/checkout 500 via_upstream
#inc002,2026-03-03 21:51:00,2026-03-03 21:52:00,payment,service_down,Stop payment for 60s,,,POST /api/checkout 500 via_upstream
#inc003,2026-03-03 22:01:00,2026-03-03 22:02:00,product-catalog,service_down,Stop product-catalog for 60s,,,GET /api/products/* 500 via_upstream

# record start time in UTC
Get-Date -AsUTC -Format "yyyy-MM-dd HH:mm:ss"

docker compose stop checkout
Start-Sleep -Seconds 60
docker compose start checkout

# record end time in UTC
Get-Date -AsUTC -Format "yyyy-MM-dd HH:mm:ss"

#Then we can do the same to other services to create more service errors

---

## One-shot Run (Export + v2 Features)

After you have:
- started SigNoz + OTel Demo,
- set `SIGNOZ_URL` and `SIGNOZ_API_KEY`,
- and prepared `datasets/incidents/incidents.csv`,

you can run the whole pipeline (Week2 + Week3) with one copy-paste block:

```powershell
cd root file location

# Week 2: export traces/logs
python scripts\export_signoz.py

# Week 3: build features (v1 + v2)
python scripts\build_features_v2.py

# Quick checks
dir datasets\exports\traces
dir datasets\exports\logs
dir datasets\service_features_v2.csv

# Show aligned rows (should not be empty if alignment works)
Import-Csv datasets\service_features_v2.csv |
  Where-Object { [int]$_.aligned_trace_span_count -gt 0 } |
  Select-Object -First 20
