# ECE1770 Cross-Modal RCA Demo (Logs + Traces) — SigNoz + OTel Demo

This repository is for the UofT ECE1770 course project: **Cross-Modal Root Cause Analysis (RCA) for Microservices**.  


> Observability platform: **SigNoz**  
> Testbed: **OpenTelemetry Demo** (docker compose)
> Open-source data: **RCAEval**  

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

### Week 4: Enhanced Feature Fusion and Ranking (Done)
 - Fusion: feature-level fusion of logs + traces + alignment

 - Key features:  
     - log_error_ratio
     - trace_error_ratio
     - aligned_ratio
     - trace_latency_p95/p99
     - callee_error_ratio
     - callee_slow_ratio

 - Models: RandomForest & GradientBoosting

 - Evaluation: case-level Top-1 / Top-3 / Top-5 / MRR

 - Outputs:

   - datasets/rcaeval_features_enhanced.csv
   - datasets/signoz_features_enhanced.csv
   - datasets/signoz_eval_summary.csv

 - Current SigNoz observation:
   - The 12-case service_down setting provides a cleaner transfer baseline
   - The 18-case multi-fault setting is harder but more useful for testing generalization
---

## We support two experiment tracks:

- **Track A: SigNoz + OpenTelemetry Demo**
  - Automated fault injection
  - Incident table generation
  - SigNoz trace/log export
  - Enhanced service-level features
  - Top-k root-cause ranking

- **Track B: RCAEval benchmark**
  - Enhanced feature extraction
  - Model training/evaluation
  - Comparison with literature baselines

---

## 1. Assumptions

Assume the repo is cloned to **D drive**:
```powershell
D:
cd "D:\ece1770-cross-modal-rca-demo"
```

## 2. Required Software
-**Docker Desktop**  
-**Python 3.x**  
-**Powershell**

Install Python dependency:
```powershell
python -m pip install requests
```
## 3. Ports
-**OpenTelemetry Demo UI: http://localhost:8080**   
-**Load generator: http://localhost:8080/loadgen**  
-**SigNoz UI: http://localhost:3302**

## 4. Start services
### 4.1 Start Signoz
```powershell
D:
cd "D:\ece1770-cross-modal-rca-demo\signoz\deploy\docker"
docker compose up -d
docker compose ps
```
Open in browser: http://localhost:3302

### 4.2 Start OpenTelemetry Demo
```powershell
D:
cd "D:\ece1770-cross-modal-rca-demo"
docker compose up -d
docker compose ps
```
Open in browser: http://localhost:8080 & http://localhost:8080/loadgen  
Keep loadgen running during fault injection.

## 5. Signoz API key
Create a Signoz API key in the UI, then create:
```powershell
notepad scripts\signoz.env
```
Then paste: 
```Plaintext 
SIGNOZ_URL=http://localhost:3302
SIGNOZ_API_KEY=PASTE_YOUR_SIGNOZ_API_KEY_HERE
```

## 6. Two experiment plans
We keep two fault plans:  
-datasets\plans\fault_plan_12_service_down.csv  
-datasets\plans\fault_plan_18_multi_fault.csv   

To use one plan, copy it into:
```Plaintext 
datasets\incidents\fault_plan.csv
```
### 12-case baseline
```powershell
Copy-Item datasets\plans\fault_plan_12_service_down.csv datasets\incidents\fault_plan.csv -Force
type datasets\incidents\fault_plan.csv
```  
### 18-case multi-fault
```powershell
Copy-Item datasets\plans\fault_plan_18_multi_fault.csv datasets\incidents\fault_plan.csv -Force
type datasets\incidents\fault_plan.csv
```

## 7. TrackA - Sginoz production-like validation
### Run the full pipeline in this order:

#### StepA1: Automated fault injection
```powershell
python scripts\Signoz\run_fault_injection.py
```
This generates:
```Plaintext 
datasets\incidents\incidents.csv
```
Check:
```powershell
(Get-Content datasets\incidents\incidents.csv).Count
type datasets\incidents\incidents.csv
```

#### StepA2: Export traces/logs from SigNoz
```powershell
python scripts\Signoz\export_signoz.py
```
Check:
```powershell
dir datasets\exports\traces
dir datasets\exports\logs
```
This export still follows the original Week2 design: traces = error spans, logs = alignable logs with trace_id and span_id.

#### StepA3: Extract enhanced features
```powershell
python scripts\Signoz\extract_features_signoz_enhanced.py
```
This generates:
```Plaintext 
datasets\signoz_features_enhanced.csv
```
Check:
```powershell
type datasets\signoz_features_enhanced.csv | Select-Object -First 10
```
#### StepA4: Train and evaluate
```powershell
python scripts\Signoz\train_signoz_enhanced.py
type datasets\signoz_eval_summary.csv
```
This generates:
```Plaintext 
datasets\signoz_predictions_enhanced.csv

datasets\signoz_eval_summary.csv

datasets\signoz_feature_importance.csv
```

## 8. TrackB - RCAEval benchamark validation
#### StepB1: Extract enhanced features
```powershell
python scripts\RCAEval\extract_features_enhanced.py
```
#### StepB2: Train/evaluate
```powershell
python scripts\RCAEval\train_enhanced_fixed.py
```
#### StepB3: Show tables
```powershell
python scripts\RCAEval\show_tables.py
```

This track compares out method against literature baselines such as BARO/RCD/CIRCA using reported benchmark numbers, rather than re-implmenting them from scratch.

## 9. Archive results
### To avoid overwriting experiments:
```powershell
mkdir datasets\results_archive -Force
mkdir datasets\results_archive\12_service_down -Force
mkdir datasets\results_archive\18_multi_fault -Force
```
### Archive 12-case results
```powershell
Copy-Item datasets\incidents\incidents.csv datasets\results_archive\12_service_down\incidents.csv -Force
Copy-Item datasets\signoz_features_enhanced.csv datasets\results_archive\12_service_down\signoz_features_enhanced.csv -Force
Copy-Item datasets\signoz_eval_summary.csv datasets\results_archive\12_service_down\signoz_eval_summary.csv -Force
Copy-Item datasets\signoz_predictions_enhanced.csv datasets\results_archive\12_service_down\signoz_predictions_enhanced.csv -Force
Copy-Item datasets\signoz_feature_importance.csv datasets\results_archive\12_service_down\signoz_feature_importance.csv -Force
```
### Archive 18-case results
```powershell
Copy-Item datasets\incidents\incidents.csv datasets\results_archive\18_multi_fault\incidents.csv -Force
Copy-Item datasets\signoz_features_enhanced.csv datasets\results_archive\18_multi_fault\signoz_features_enhanced.csv -Force
Copy-Item datasets\signoz_eval_summary.csv datasets\results_archive\18_multi_fault\signoz_eval_summary.csv -Force
Copy-Item datasets\signoz_predictions_enhanced.csv datasets\results_archive\18_multi_fault\signoz_predictions_enhanced.csv -Force
Copy-Item datasets\signoz_feature_importance.csv datasets\results_archive\18_multi_fault\signoz_feature_importance.csv -Force
```

## 10. Recommended main run order(One-shot)
### SigNoz
```powershell
D:
cd "D:\ece1770-cross-modal-rca-demo"

# choose one plan
Copy-Item datasets\plans\fault_plan_12_service_down.csv datasets\incidents\fault_plan.csv -Force
# or:
# Copy-Item datasets\plans\fault_plan_18_multi_fault.csv datasets\incidents\fault_plan.csv -Force

python scripts\run_fault_injection.py
python scripts\export_signoz.py
python scripts\extract_features_signoz_enhanced.py
python scripts\train_signoz_enhanced.py
```

### RCAEval benchmark
```powershell
python scripts\RCAEval\extract_features_enhanced.py
python scripts\RCAEval\train_enhanced_fixed.py
python scripts\RCAEval\show_tables.py
```

## 11. Notes
-**Track A (SigNoz) is used for production-like validation**  
-**Track B (RCAEval) is used for benchmark/methodology validation**  

### Current latest project direction is:
1. no embedding required for reproduction
2. focus on logs + traces + alignment + enhanced feature fusion
3. compare with literature baselines on RCAEval
4. compare baseline vs harder setting on SigNoz