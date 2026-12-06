"""Analysis engine: owner's monthly records -> growth class, reasons, forecast, risks."""
import json
import warnings
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from statsmodels.tsa.holtwinters import ExponentialSmoothing

ART = Path(__file__).resolve().parent.parent / "ml_artifacts"
_bundle = joblib.load(ART / "growth_classifier.joblib")
MODEL, FEATURES = _bundle["model"], _bundle["features"]
SI = {int(k): float(v) for k, v in json.loads((ART / "seasonal_index.json").read_text()).items()}
CFG = json.loads((ART / "forecast_config.json").read_text())
MIN_HISTORY = CFG["min_history"]

FEATURE_LABELS = {
    "adj_growth_past": "Revenue trend over the last quarter",
    "adj_last_vs_mean6": "Latest month vs your 6-month average",
    "adj_vol6": "Revenue stability over 6 months",
    "dev_base": "Recent revenue vs your usual level",
    "month_num": "Time of year",
    "cust_growth_past": "Customer count trend",
    "rev_per_cust_chg": "Spend per customer trend",
    "margin": "Profit margin",
    "margin_chg": "Margin change vs previous quarter",
    "margin_dev": "Margin vs your usual margin",
}


def pct(v):
    return f"{v:+.1%}"


def pp(v):
    return f"{v * 100:+.1f} percentage points"


# ---------- 1. validation and preparation ----------
def prepare(records):
    df = pd.DataFrame(records)
    need = {"month", "revenue", "expenses", "customers"}
    if not need.issubset(df.columns):
        raise ValueError(f"records need the columns {sorted(need)}")
    df["month"] = pd.to_datetime(df["month"]).dt.to_period("M").dt.to_timestamp()
    df = df.sort_values("month").reset_index(drop=True)
    expected = pd.date_range(df["month"].iloc[0], periods=len(df), freq="MS")
    if not (df["month"].to_numpy() == expected.to_numpy()).all():
        raise ValueError("months must be consecutive, with no gaps or duplicates")
    for c in ("revenue", "expenses", "customers"):
        df[c] = pd.to_numeric(df[c])
    df["profit"] = df["revenue"] - df["expenses"]
    df["cal"] = df["month"].dt.month
    df["adj"] = df["revenue"] / df["cal"].map(SI)      # seasonally adjusted revenue
    return df


def kpis(df):
    last = df.iloc[-1]
    rev3 = df["revenue"].iloc[-3:].sum()
    return {
        "month": last["month"].strftime("%Y-%m"),
        "revenue": float(last["revenue"]), "expenses": float(last["expenses"]),
        "profit": float(last["profit"]), "customers": float(last["customers"]),
        "avg_revenue_3m": float(df["revenue"].iloc[-3:].mean()),
        "margin_3m": float(df["profit"].iloc[-3:].sum() / rev3) if rev3 > 0 else None,
    }


# ---------- 2. features: identical definitions to the training notebook ----------
def latest_features(df):
    adj, rev = df["adj"].to_numpy(), df["revenue"].to_numpy()
    cust, prof = df["customers"].to_numpy(), df["profit"].to_numpy()
    if (rev <= 0).any() or (cust <= 0).any():
        raise ValueError("revenue and customers must be positive for personalised analysis")
    mean6 = adj[-6:].mean()
    rev3, revp3 = rev[-3:].sum(), rev[-6:-3].sum()
    cust3, custp3 = cust[-3:].sum(), cust[-6:-3].sum()
    margin = prof[-3:].sum() / rev3
    return {
        "adj_growth_past": adj[-3:].sum() / adj[-6:-3].sum() - 1,
        "adj_last_vs_mean6": adj[-1] / mean6 - 1,
        "adj_vol6": adj[-6:].std(ddof=1) / mean6,
        "dev_base": adj[-3:].mean() / np.median(adj) - 1,
        "month_num": int(df["cal"].iloc[-1]),
        "cust_growth_past": cust3 / custp3 - 1,
        "rev_per_cust_chg": (rev3 / cust3) / (revp3 / custp3) - 1,
        "margin": margin,
        "margin_chg": margin - prof[-6:-3].sum() / revp3,
        "margin_dev": margin - np.median(prof / rev),
    }


# ---------- 3. explanation (SHAP) ----------
_explainer = None

REASON_TEXT = {
    "adj_growth_past":   lambda v: f"Revenue changed {pct(v)} over the last quarter versus the quarter before (seasonally adjusted)",
    "adj_last_vs_mean6": lambda v: f"The latest month is {pct(v)} against your 6-month average",
    "adj_vol6":          lambda v: f"Monthly revenue has swung by about {v:.0%} around its average over 6 months",
    "dev_base":          lambda v: f"Recent revenue is {pct(v)} against your usual level",
    "cust_growth_past":  lambda v: f"Customer count changed {pct(v)} versus the previous quarter",
    "rev_per_cust_chg":  lambda v: f"Spend per customer changed {pct(v)} versus the previous quarter",
    "margin":            lambda v: f"Profit margin over the last 3 months is {v:.1%}",
    "margin_chg":        lambda v: f"Profit margin moved {pp(v)} versus the previous quarter",
    "margin_dev":        lambda v: f"Profit margin is {pp(v)} against your usual margin",
}
def explain(X, class_idx, top=3):
    global _explainer
    import shap                      # imported lazily because it is heavy
    if _explainer is None:
        _explainer = shap.TreeExplainer(MODEL)
    sv = _explainer.shap_values(X)
    sv = np.stack(sv, axis=-1) if isinstance(sv, list) else np.asarray(sv)   # (1, features, classes)
    contrib = sv[0, :, class_idx]
    order = np.argsort(-np.abs(contrib))[:top]
    return [{"feature": FEATURES[i], "label": FEATURE_LABELS[FEATURES[i]],
             "text": REASON_TEXT[FEATURES[i]](float(X.iloc[0, i])),
             "value": round(float(X.iloc[0, i]), 4),
             "supports_prediction": bool(contrib[i] > 0),
             "impact": round(float(contrib[i]), 4)} for i in order]


# ---------- 4. forecast ----------
def forecast(df, horizon=3):
    y = df["adj"].to_numpy()
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            fit = ExponentialSmoothing(y, trend="add", damped_trend=True,
                                       initialization_method="estimated").fit()
        base, method = np.clip(fit.forecast(horizon), 0, None), "damped_holt"
    except Exception:
        base, method = np.repeat(y[-3:].mean(), horizon), "seasonal_naive"
    out, last = [], df["month"].iloc[-1]
    for h in range(1, horizon + 1):
        m = last + pd.DateOffset(months=h)
        expected = base[h - 1] * SI[m.month]
        band = CFG["bands"][str(h)]
        out.append({"month": m.strftime("%Y-%m"), "expected": round(float(expected)),
                    "low": round(float(expected * (1 + band["low"]))),
                    "high": round(float(expected * (1 + band["high"])))})
    return out, method


# ---------- 5. risks and targets ----------
def _level(v, medium, high, below=True):
    if below:
        return "high" if v < high else "medium" if v < medium else None
    return "high" if v > high else "medium" if v > medium else None


def target_progress(df, targets):
    if not targets or not targets.get("monthly_revenue"):
        return None
    t = float(targets["monthly_revenue"])
    avg3 = float(df["revenue"].iloc[-3:].mean())
    ratio = avg3 / t
    status = "on_track" if ratio >= 0.95 else "behind" if ratio >= 0.85 else "far_behind"
    return {"target_monthly_revenue": t, "avg_last_3_months": round(avg3),
            "achievement": round(ratio, 3), "status": status}


def risk_flags(df, f, tp):
    rules = [
        ("revenue_trend", f["adj_growth_past"], -0.06, -0.12, True,
         f"Revenue changed {pct(f['adj_growth_past'])} vs the previous quarter (seasonally adjusted)."),
        ("below_usual_level", f["dev_base"], -0.08, -0.16, True,
         f"Recent revenue is {pct(f['dev_base'])} against your own usual level."),
        ("margin_squeeze", f["margin_chg"], -0.03, -0.06, True,
         f"Profit margin moved {pp(f['margin_chg'])} vs the previous quarter."),
        ("margin_below_usual", f["margin_dev"], -0.03, -0.05, True,
         f"Profit margin is {pp(f['margin_dev'])} against your usual margin."),
        ("customer_decline", f["cust_growth_past"], -0.07, -0.14, True,
         f"Customer count changed {pct(f['cust_growth_past'])} vs the previous quarter."),
        ("unstable_revenue", f["adj_vol6"], 0.12, 0.20, False,
         "Revenue has been unusually unstable over the last 6 months."),
        ("latest_month_drop", f["adj_last_vs_mean6"], -0.10, -0.20, True,
         f"The latest month is {pct(f['adj_last_vs_mean6'])} against your 6-month average (seasonally adjusted)."),
    ]
    risks = []
    for code, v, med, high, below, msg in rules:
        sev = _level(v, med, high, below)
        if sev:
            risks.append({"code": code, "severity": sev, "message": msg})
    if (df["profit"].iloc[-3:] < 0).any():
        risks.append({"code": "loss_month", "severity": "high",
                      "message": "At least one of the last 3 months was loss-making."})
    if tp and tp["status"] != "on_track":
        risks.append({"code": "target_gap", "severity": "high" if tp["status"] == "far_behind" else "medium",
                      "message": f"Average revenue is {tp['achievement']:.0%} of your monthly target."})
    order = {"high": 0, "medium": 1}
    return sorted(risks, key=lambda r: order[r["severity"]])


def basic_insights(df, tp):
    risks = []
    if len(df) >= 2 and df["adj"].iloc[-2] > 0:
        change = df["adj"].iloc[-1] / df["adj"].iloc[-2] - 1      # seasonally adjusted
        if change < -0.10:
            risks.append({"code": "revenue_drop", "severity": "medium",
                          "message": f"Revenue changed {pct(change)} vs last month after adjusting for seasonality."})
    if (df["profit"] < 0).any():
        risks.append({"code": "loss_month", "severity": "high", "message": "You have a loss-making month."})
    total_rev = df["revenue"].sum()
    if total_rev > 0 and df["profit"].sum() / total_rev < 0.05:
        risks.append({"code": "thin_margin", "severity": "medium",
                      "message": "Your profit margin is below 5%."})
    if tp and tp["status"] != "on_track":
        risks.append({"code": "target_gap", "severity": "medium",
                      "message": f"Average revenue is {tp['achievement']:.0%} of your monthly target."})
    tips = [f"Keep adding monthly records: personalised predictions unlock after {MIN_HISTORY} months.",
            "Track expenses by category to find where margin is lost.",
            "Compare each month with the same month last year once you have it."]
    return risks, tips


# ---------- 6. the one function the backend calls ----------
def analyze(records, targets=None, force_basic=False):
    df = prepare(records)
    n = len(df)
    tp = target_progress(df, targets)
    result = {"months_of_history": n, "min_history": MIN_HISTORY, "kpis": kpis(df), "target": tp}
    if n < MIN_HISTORY or force_basic: 
        risks, tips = basic_insights(df, tp)
        result.update(mode="basic", risks=risks, recommendations=tips, growth=None, forecast=None)
        return result
    f = latest_features(df)
    X = pd.DataFrame([f])[FEATURES]
    proba = MODEL.predict_proba(X)[0]
    idx = int(np.argmax(proba))
    fc, method = forecast(df)
    result.update(
        mode="personalised",
        growth={"label": str(MODEL.classes_[idx]),
                "confidence": "low" if np.sort(proba)[-1] - np.sort(proba)[-2] < 0.10 else "moderate",
                "probabilities": {str(c): round(float(p), 3) for c, p in zip(MODEL.classes_, proba)},
                "reasons": explain(X, idx)},
        forecast=fc, forecast_method=method,
        risks=risk_flags(df, f, tp),
    )
    return result