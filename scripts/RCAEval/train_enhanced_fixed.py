import pandas as pd
import numpy as np
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler
from sklearn.ensemble import RandomForestClassifier, GradientBoostingClassifier
from pathlib import Path
import warnings
warnings.filterwarnings('ignore')
#determine wheather the rc service listed in top k list 
def calculate_topk_accuracy(y_true, y_scores, k=5):
    sorted_idx = np.argsort(-y_scores)[:k]
    true_idx = np.where(y_true == 1)[0]
    return 1 if len(true_idx) > 0 and true_idx[0] in sorted_idx else 0
#evaluate by row, check if the models can list the rc service in top k list for each case
def evaluate_topk_per_case(features_df, model, scaler, feature_cols):
    results = []
    
    for case_id in features_df['case_id'].unique():
        case_data = features_df[features_df['case_id'] == case_id].copy()
        if len(case_data) == 0:
            continue
        
        X = scaler.transform(case_data[feature_cols].fillna(0).values)
        y_true = case_data['is_root_cause'].values
        
        try:
            y_scores = model.predict_proba(X)[:, 1] if hasattr(model, 'predict_proba') else model.decision_function(X)
        except:
            continue
        
        results.append({
            'case_id': case_id,
            'system': case_data['system'].iloc[0],
            'fault_type': case_data['fault_type'].iloc[0],
            'top1': calculate_topk_accuracy(y_true, y_scores, 1),
            'top3': calculate_topk_accuracy(y_true, y_scores, 3),
            'top5': calculate_topk_accuracy(y_true, y_scores, 5),
        })
    
    return pd.DataFrame(results)
#train models
def train_model(features_df, model_name, model):
    print(f"\nTraining {model_name}...")
    #choose training features
    feature_cols = [c for c in features_df.columns if c not in 
                    ['case_id', 'system', 'service', 'is_root_cause', 'fault_type']]
    #case ID
    all_cases = features_df['case_id'].unique()
    np.random.seed(42)
    np.random.shuffle(all_cases)
    #split by case(one case contains multi services), no data leak
    split_idx = int(len(all_cases) * 0.8)
    train_cases = all_cases[:split_idx]
    test_cases = all_cases[split_idx:]
    
    train_data = features_df[features_df['case_id'].isin(train_cases)]
    test_data = features_df[features_df['case_id'].isin(test_cases)]
    
    scaler = StandardScaler()
    X_train = scaler.fit_transform(train_data[feature_cols].fillna(0).values)
    y_train = train_data['is_root_cause'].values
    #learning
    model.fit(X_train, y_train)
    #evaluation
    results = evaluate_topk_per_case(test_data, model, scaler, feature_cols)
    print(f"  Train: {len(train_cases)} cases, Test: {len(test_cases)} cases")
    
    return results

if __name__ == "__main__":
    features_df = pd.read_csv("datasets/rcaeval_features_enhanced.csv")
    print(f"Loaded {features_df.shape[0]} samples, {features_df['case_id'].nunique()} cases")
    
    models = {
        'Random Forest': RandomForestClassifier(
            n_estimators=100, max_depth=15, class_weight='balanced', random_state=42
        ),
        'Gradient Boosting': GradientBoostingClassifier(
            n_estimators=100, max_depth=7, random_state=42
        ),
    }
    
    all_results = {}
    for model_name, model in models.items():
        try:
            all_results[model_name] = train_model(features_df, model_name, model)
        except Exception as e:
            print(f"Error in {model_name}: {e}")
    
    print("\nResults:")
    
    for model_name, results in all_results.items():
        top1 = results['top1'].mean() * 100
        top3 = results['top3'].mean() * 100
        top5 = results['top5'].mean() * 100
        print(f"  {model_name}: Top-1={top1:.1f}%, Top-3={top3:.1f}%, Top-5={top5:.1f}%")
    
    if all_results:
        best_model = max(all_results.keys(), key=lambda x: all_results[x]['top5'].mean())
        best_results = all_results[best_model]
        
        print(f"\nBy Fault Type ({best_model}):")
        for ft in sorted(best_results['fault_type'].unique()):
            ft_data = best_results[best_results['fault_type'] == ft]
            top5 = ft_data['top5'].mean() * 100
            count = len(ft_data)
            print(f"  {ft.upper()}: {top5:.1f}% (n={count})")
        
        output_dir = Path("datasets/results")
        output_dir.mkdir(parents=True, exist_ok=True)
        for model_name, results in all_results.items():
            fname = model_name.replace(' ', '_').lower() + '_enhanced.csv'
            results.to_csv(output_dir / fname, index=False)
        
        print(f"\n✓ Saved to {output_dir}")
