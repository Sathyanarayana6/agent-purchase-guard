"""Evaluation gate: a model version must pass these checks before it can be promoted.

Usage: python -m ml.evaluate [--version N]   (defaults to the newest version)
Exits with code 1 if the gate fails, so CI stops.
"""

import argparse
import json
from pathlib import Path

import mlflow.sklearn
import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, roc_auc_score, roc_curve

from ml.features import FEATURES
from ml.registry import MODEL_NAME, latest_version, setup

# Minimums a model must meet. Set from the first baseline model on this data:
# the synthetic labels include random noise, so no model can be perfect.
GATE = {
    "roc_auc": 0.85,  # overall ranking quality
    "recall_at_1pct_fpr": 0.20,  # share of fraud caught while flagging only 1% of good purchases
    "fraud_caught_at_step_up": 0.35,  # share of fraud that reaches STEP_UP or DECLINE
}
# Same thresholds as config/policies/default.yaml (score is a calibrated fraud probability).
DECLINE_THRESHOLD = 0.5
STEP_UP_THRESHOLD = 0.1


def evaluate(model, test: pd.DataFrame) -> dict:
    y = test["is_fraud"].to_numpy()
    scores = model.predict_proba(test[FEATURES])[:, 1]
    fpr, tpr, _ = roc_curve(y, scores)
    flagged = scores >= STEP_UP_THRESHOLD
    declined = scores >= DECLINE_THRESHOLD
    return {
        "roc_auc": float(roc_auc_score(y, scores)),
        "pr_auc": float(average_precision_score(y, scores)),
        "recall_at_1pct_fpr": float(np.interp(0.01, fpr, tpr)),
        "step_up_or_decline_rate": float(flagged.mean()),
        "fraud_caught_at_step_up": float(flagged[y == 1].mean()),
        "decline_precision": float(y[declined].mean()) if declined.any() else 0.0,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--version")
    args = parser.parse_args()

    client = setup()
    version = args.version or latest_version(client)
    model = mlflow.sklearn.load_model(f"models:/{MODEL_NAME}/{version}")
    metrics = evaluate(model, pd.read_csv(Path("data") / "test.csv"))

    passed = all(metrics[k] >= v for k, v in GATE.items())
    for key, value in metrics.items():
        client.set_model_version_tag(MODEL_NAME, version, f"eval_{key}", f"{value:.4f}")
    client.set_model_version_tag(MODEL_NAME, version, "gate", "passed" if passed else "failed")

    Path("reports").mkdir(exist_ok=True)
    (Path("reports") / "eval.json").write_text(json.dumps({"version": version, "passed": passed, **metrics}, indent=2))

    print(f"version={version} gate={'PASSED' if passed else 'FAILED'}")
    for key, value in metrics.items():
        limit = f"  (gate >= {GATE[key]})" if key in GATE else ""
        print(f"  {key:26s} {value:.4f}{limit}")
    raise SystemExit(0 if passed else 1)


if __name__ == "__main__":
    main()
