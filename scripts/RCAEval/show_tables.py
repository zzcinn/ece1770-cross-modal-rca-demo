import pandas as pd
from pathlib import Path

results_dir = Path("datasets/results")

rf = pd.read_csv(results_dir / "random_forest_enhanced.csv")
gb = pd.read_csv(results_dir / "gradient_boosting_enhanced.csv")

print("Table 1: Overall Performance\n")
overall = []
for name, df in [('Random Forest', rf), ('Gradient Boosting', gb)]:
    overall.append({
        'Model': name,
        'Top-1': f"{df['top1'].mean():.1%}",
        'Top-3': f"{df['top3'].mean():.1%}",
        'Top-5': f"{df['top5'].mean():.1%}",
        'Cases': len(df)
    })
print(pd.DataFrame(overall).to_string(index=False))

best_model = gb if gb['top5'].mean() > rf['top5'].mean() else rf

print(f"\n\nTable 2: By Fault Type (Best Model)\n")
fault = []
for ft in sorted(best_model['fault_type'].unique()):
    ft_data = best_model[best_model['fault_type'] == ft]
    fault.append({
        'Fault': ft.upper(),
        'Cases': len(ft_data),
        'Top-1': f"{ft_data['top1'].mean():.1%}",
        'Top-3': f"{ft_data['top3'].mean():.1%}",
        'Top-5': f"{ft_data['top5'].mean():.1%}",
    })
print(pd.DataFrame(fault).to_string(index=False))

print("\n\nTable 3: By System\n")
systems = []
for sys in sorted(best_model['system'].unique()):
    sys_data = best_model[best_model['system'] == sys]
    systems.append({
        'System': sys,
        'Cases': len(sys_data),
        'Top-1': f"{sys_data['top1'].mean():.1%}",
        'Top-3': f"{sys_data['top3'].mean():.1%}",
        'Top-5': f"{sys_data['top5'].mean():.1%}",
    })
print(pd.DataFrame(systems).to_string(index=False))

print(f"\n✓ Saved to {results_dir}/")
