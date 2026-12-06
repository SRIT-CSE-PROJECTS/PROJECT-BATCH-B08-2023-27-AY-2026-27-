import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.services.analysis import analyze

root = Path(__file__).resolve().parents[2]
df = pd.read_csv(root / "ml/data/processed/monthly_full.csv")
store = df[df["Store"] == df["Store"].iloc[0]].sort_values("month")
store = store.assign(expenses=store["expenses"] + store["loan_payment"])   # total expenses incl. loan
records = store[["month", "revenue", "expenses", "customers"]].to_dict("records")

for n in (4, 12, 24):
    print(f"\n=== first {n} months ===")
    print(json.dumps(analyze(records[:n], targets={"monthly_revenue": 150000}), indent=2, default=str))