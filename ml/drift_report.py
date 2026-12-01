"""Compare live traffic with the training data and flag when the model should be retrained.

Uses the Population Stability Index (PSI), the standard drift measure in credit and fraud risk:
  PSI < 0.1 stable, 0.1-0.25 moderate shift, > 0.25 significant shift.

Usage: python -m ml.drift_report [--current data/live_drifted.csv] [--threshold 0.25]
Writes reports/drift.json and reports/drift.html. Exit code 2 means "retrain recommended",
so a scheduler or CI job can act on it.
Retrain: python -m ml.train && python -m ml.evaluate && python -m ml.promote
"""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from ml.features import CATEGORIES, FEATURES

PSI_DRIFT = 0.25
DISCRETE = {"category", "hour", "is_new_merchant", "txn_last_hour", "is_agent", "is_foreign"}


def psi(reference: pd.Series, current: pd.Series, discrete: bool, bins: int = 10) -> float:
    if discrete:
        values = sorted(set(reference.unique()) | set(current.unique()))
        ref = reference.value_counts(normalize=True).reindex(values, fill_value=0).to_numpy()
        cur = current.value_counts(normalize=True).reindex(values, fill_value=0).to_numpy()
    else:
        edges = np.unique(np.quantile(reference, np.linspace(0, 1, bins + 1)))
        edges[0], edges[-1] = -np.inf, np.inf
        ref = np.histogram(reference, edges)[0] / len(reference)
        cur = np.histogram(current, edges)[0] / len(current)
    ref, cur = np.clip(ref, 1e-4, None), np.clip(cur, 1e-4, None)
    return float(np.sum((cur - ref) * np.log(cur / ref)))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--reference", default="data/train.csv")
    parser.add_argument("--current", default="data/live_drifted.csv")
    parser.add_argument("--threshold", type=float, default=0.25, help="share of drifted features that triggers retraining")
    args = parser.parse_args()

    reference = pd.read_csv(args.reference)
    current = pd.read_csv(args.current)

    rows = []
    for f in FEATURES:
        value = psi(reference[f], current[f], f in DISCRETE)
        rows.append({
            "feature": f,
            "psi": round(value, 4),
            "drift": value >= PSI_DRIFT,
            "reference_mean": round(float(reference[f].mean()), 3),
            "current_mean": round(float(current[f].mean()), 3),
        })
    drifted = [r["feature"] for r in rows if r["drift"]]
    share = len(drifted) / len(FEATURES)
    summary = {
        "reference": args.reference,
        "current": args.current,
        "drifted_features": drifted,
        "drift_share": round(share, 3),
        "retrain_recommended": share >= args.threshold,
        "features": rows,
    }
    if "is_fraud" in current and "is_fraud" in reference:
        summary["fraud_rate"] = {"reference": round(float(reference.is_fraud.mean()), 4), "current": round(float(current.is_fraud.mean()), 4)}

    Path("reports").mkdir(exist_ok=True)
    Path("reports/drift.json").write_text(json.dumps(summary, indent=2))
    Path("reports/drift.html").write_text(_html(summary))

    for r in rows:
        print(f"  {r['feature']:16s} PSI={r['psi']:.3f} {'DRIFT' if r['drift'] else ''}")
    print(f"drift share {share:.0%} -> {'RETRAIN RECOMMENDED' if summary['retrain_recommended'] else 'stable'}")
    print("report: reports/drift.html")
    raise SystemExit(2 if summary["retrain_recommended"] else 0)


def _html(s: dict) -> str:
    body = "".join(
        f"<tr class='{'bad' if r['drift'] else ''}'><td>{r['feature']}</td><td>{r['psi']:.3f}</td>"
        f"<td>{r['reference_mean']}</td><td>{r['current_mean']}</td><td>{'yes' if r['drift'] else 'no'}</td></tr>"
        for r in s["features"]
    )
    verdict = "Retrain recommended" if s["retrain_recommended"] else "Stable"
    return f"""<!doctype html><meta charset=utf-8><title>Drift report</title>
<style>body{{font-family:system-ui;margin:2rem}}td,th{{padding:.4rem .8rem;border-bottom:1px solid #ddd}}.bad{{background:#fde2e1}}</style>
<h1>Drift report: {verdict}</h1><p>{s['current']} vs {s['reference']}. Drifted features: {len(s['drifted_features'])}/{len(s['features'])}
(PSI &ge; {PSI_DRIFT}). Categories: {', '.join(CATEGORIES)}.</p>
<table><tr><th>Feature</th><th>PSI</th><th>Training mean</th><th>Live mean</th><th>Drift</th></tr>{body}</table>"""


if __name__ == "__main__":
    main()
