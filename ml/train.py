"""Train the fraud model, log it to MLflow, and register a new model version.

Usage: python -m ml.train [--max-iter 300] [--learning-rate 0.08] [--sample 0]
"""

import argparse
from pathlib import Path

import mlflow
import mlflow.sklearn
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import average_precision_score, roc_auc_score

from ml.features import CATEGORICAL_MASK, FEATURES
from ml.registry import EXPERIMENT, MODEL_NAME, SKOPS_TRUSTED_TYPES, setup

DATA_DIR = Path("data")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--max-iter", type=int, default=300)
    parser.add_argument("--learning-rate", type=float, default=0.08)
    parser.add_argument("--max-leaf-nodes", type=int, default=31)
    parser.add_argument("--sample", type=int, default=0, help="train on N rows only (CI smoke run)")
    args = parser.parse_args()

    setup()
    mlflow.set_experiment(EXPERIMENT)

    train = pd.read_csv(DATA_DIR / "train.csv")
    test = pd.read_csv(DATA_DIR / "test.csv")
    if args.sample:
        train = train.sample(n=min(args.sample, len(train)), random_state=0)

    params = {
        "max_iter": args.max_iter,
        "learning_rate": args.learning_rate,
        "max_leaf_nodes": args.max_leaf_nodes,
    }
    model = HistGradientBoostingClassifier(
        categorical_features=CATEGORICAL_MASK, early_stopping=True, random_state=0, **params
    )

    with mlflow.start_run() as run:
        mlflow.log_params({**params, "train_rows": len(train), "features": ",".join(FEATURES)})
        model.fit(train[FEATURES], train["is_fraud"])

        scores = model.predict_proba(test[FEATURES])[:, 1]
        metrics = {
            "test_roc_auc": roc_auc_score(test["is_fraud"], scores),
            "test_pr_auc": average_precision_score(test["is_fraud"], scores),
        }
        mlflow.log_metrics(metrics)

        info = mlflow.sklearn.log_model(
            model,
            name="model",
            registered_model_name=MODEL_NAME,
            input_example=test[FEATURES].head(3),
            skops_trusted_types=SKOPS_TRUSTED_TYPES,
        )

    print(f"run={run.info.run_id} version={info.registered_model_version} " + " ".join(f"{k}={v:.4f}" for k, v in metrics.items()))


if __name__ == "__main__":
    main()
