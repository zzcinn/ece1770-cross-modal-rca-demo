import os
from collections import defaultdict
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier, GradientBoostingClassifier

def get_models():
    return {
        "rf": RandomForestClassifier(
            n_estimators=200,
            class_weight="balanced",
            random_state=42,
            n_jobs=-1,
        ),
        "gb": GradientBoostingClassifier(
            n_estimators=150,
            learning_rate=0.05,
            max_depth=3,
            random_state=42,
        ),
    }

def compute_metrics(ranks):
    if not ranks:
        return {
            "num_cases": 0,
            "top1": 0.0,
            "top3": 0.0,
            "top5": 0.0,
            "mrr": 0.0,
        }

    ranks = np.array(ranks, dtype=float)
    return {
        "num_cases": int(len(ranks)),
        "top1": float(np.mean(ranks <= 1)),
        "top3": float(np.mean(ranks <= 3)),
        "top5": float(np.mean(ranks <= 5)),
        "mrr": float(np.mean(1.0 / ranks)),
    }

def main():
    root = os.getcwd()
    in_path = os.path.join(root, "datasets", "signoz_features_enhanced.csv")
    out_pred = os.path.join(root, "datasets", "signoz_predictions_enhanced.csv")
    out_sum = os.path.join(root, "datasets", "signoz_eval_summary.csv")
    out_imp = os.path.join(root, "datasets", "signoz_feature_importance.csv")

    df = pd.read_csv(in_path)

    required_cols = ["case_id", "service", "root_service", "fault_type", "is_root_cause"]
    for col in required_cols:
        if col not in df.columns:
            raise ValueError(f"Missing required column: {col}")

    exclude_cols = {
        "case_id",
        "system",
        "service",
        "root_service",
        "fault_type",
        "is_root_cause",
        "v",
    }

    feature_cols = [
        c for c in df.columns
        if c not in exclude_cols and pd.api.types.is_numeric_dtype(df[c])
    ]

    if not feature_cols:
        raise ValueError("No numeric feature columns found")

    df[feature_cols] = df[feature_cols].fillna(0)
    case_ids = sorted(df["case_id"].unique().tolist())

    if len(case_ids) < 2:
        raise ValueError("Need at least 2 cases")

    all_predictions = []
    summary_rows = []
    importance_rows = []

    for model_name, model in get_models().items():
        print(f"\nModel: {model_name}")

        ranks = []
        fold_importance = defaultdict(list)

        for holdout_case in case_ids:
            train_df = df[df["case_id"] != holdout_case].copy()
            test_df = df[df["case_id"] == holdout_case].copy()

            X_train = train_df[feature_cols]
            y_train = train_df["is_root_cause"].astype(int)
            X_test = test_df[feature_cols]

            if y_train.nunique() < 2:
                continue

            model.fit(X_train, y_train)

            if hasattr(model, "predict_proba"):
                scores = model.predict_proba(X_test)[:, 1]
            else:
                scores = model.decision_function(X_test)

            test_df["model"] = model_name
            test_df["score"] = scores
            test_df = test_df.sort_values("score", ascending=False).copy()
            test_df["rank"] = np.arange(1, len(test_df) + 1)

            root_rows = test_df[test_df["is_root_cause"] == 1]
            if root_rows.empty:
                continue

            root_rank = int(root_rows["rank"].min())
            ranks.append(root_rank)
            print(f"{holdout_case}: rank={root_rank}")

            all_predictions.append(test_df)

            if hasattr(model, "feature_importances_"):
                for feat, val in zip(feature_cols, model.feature_importances_):
                    fold_importance[feat].append(float(val))

        metrics = compute_metrics(ranks)
        summary_rows.append({"model": model_name, **metrics})

        for feat in feature_cols:
            vals = fold_importance.get(feat, [])
            importance_rows.append({
                "model": model_name,
                "feature": feat,
                "importance_mean": float(np.mean(vals)) if vals else 0.0,
                "importance_std": float(np.std(vals)) if vals else 0.0,
            })

    if all_predictions:
        pd.concat(all_predictions, ignore_index=True).to_csv(out_pred, index=False)

    if summary_rows:
        sum_df = pd.DataFrame(summary_rows)
        sum_df.to_csv(out_sum, index=False)
        print("\nSummary:")
        print(sum_df.to_string(index=False))

    if importance_rows:
        imp_df = pd.DataFrame(importance_rows).sort_values(
            ["model", "importance_mean"], ascending=[True, False]
        )
        imp_df.to_csv(out_imp, index=False)

        print("\nTop feature importances:")
        for model_name in imp_df["model"].unique():
            print(f"\n[{model_name}]")
            print(imp_df[imp_df["model"] == model_name].head(10).to_string(index=False))

if __name__ == "__main__":
    main()