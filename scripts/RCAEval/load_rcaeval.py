import pandas as pd
from pathlib import Path
from typing import Dict, List

class RCAEvalLoader:
    def __init__(self, base_path: str = "external_datasets/RCAEval/datasets/RE2"):
        self.base_path = Path(base_path)
        self.systems = ["RE2-OB", "RE2-SS", "RE2-TT"]

    def get_all_cases(self, system: str = None) -> List[Dict]:
        cases = []

        if system:
            systems_to_process = [system]
        else:
            systems_to_process = self.systems

        for sys_name in systems_to_process:
            sys_path = self.base_path/sys_name
            if not sys_path.exists():
                continue

            case_dirs = [d for d in sys_path.iterdir() if d.is_dir()]

            for case_dir in case_dirs:
                case_name = case_dir.name
                parts = case_name.split("_")

                if len(parts) >= 2:
                    root_cause_service = "_".join(parts[:-1])
                    fault_type = parts[-1]
                else:
                    root_cause_service = case_name
                    fault_type = "unknown"

                sub_dirs = sorted([d for d in case_dir.iterdir() if d.is_dir() and d.name.isdigit()])

                for sub_dir in sub_dirs:
                    metrics_path = sub_dir / "metrics.csv"
                    logs_path = sub_dir / "logs.csv"
                    traces_path = sub_dir / "traces.csv"
                    inject_time_path = sub_dir / "inject_time.txt"

                    case_info = {
                        "system": sys_name,
                        "case_name": case_name,
                        "root_cause": root_cause_service,
                        "fault_type": fault_type,
                        "path": sub_dir,
                        "metrics_path": metrics_path,
                        "logs_path": logs_path,
                        "traces_path": traces_path,
                        "inject_time_path": inject_time_path,}

                    if metrics_path.exists():
                        cases.append(case_info)

        return cases

    def _read_csv_or_empty(self, file_path: Path) -> pd.DataFrame:
        try:
            return pd.read_csv(file_path)
        except Exception:
            return pd.DataFrame()

    def load_metrics(self, case_info: Dict) -> pd.DataFrame:
        return self._read_csv_or_empty(case_info["metrics_path"])

    def load_logs(self, case_info: Dict) -> pd.DataFrame:
        return self._read_csv_or_empty(case_info["logs_path"])

    def load_traces(self, case_info: Dict) -> pd.DataFrame:
        return self._read_csv_or_empty(case_info["traces_path"])

    def get_inject_time(self, case_info: Dict) -> int:
        try:
            with open(case_info["inject_time_path"], "r") as f:
                return int(f.read().strip())
        except Exception:
            return None


if __name__ == "__main__":
    from collections import Counter

    loader = RCAEvalLoader()
    all_cases = loader.get_all_cases()

    print(f"Total cases: {len(all_cases)}")

    systems = Counter([c["system"] for c in all_cases])
    print(f"Systems: {dict(systems)}")

    fault_types = Counter([c["fault_type"] for c in all_cases])
    print(f"Fault types: {dict(fault_types)}")

    if all_cases:
        case = all_cases[0]

        metrics = loader.load_metrics(case)
        logs = loader.load_logs(case)
        traces = loader.load_traces(case)
        inject_time = loader.get_inject_time(case)

        print(
            f"Shapes: metrics={metrics.shape}, logs={logs.shape}, "
            f"traces={traces.shape}, inject={inject_time}")