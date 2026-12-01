"""MLflow settings shared by training, evaluation, promotion, and the scorer."""

import os

import mlflow
from dotenv import load_dotenv
from mlflow import MlflowClient

load_dotenv()  # values from .env; real environment variables win
MODEL_NAME = "fraud-scorer"
PRODUCTION_ALIAS = "production"
EXPERIMENT = "agent-purchase-guard"

# MLflow saves sklearn models with skops, which only loads types listed as trusted.
# These are the internals of HistGradientBoostingClassifier; we train the model ourselves.
SKOPS_TRUSTED_TYPES = [
    "functools.partial",
    "sklearn.ensemble._hist_gradient_boosting.predictor.TreePredictor",
    "sklearn.utils.validation.check_array",
]


def setup() -> MlflowClient:
    mlflow.set_tracking_uri(os.getenv("MLFLOW_TRACKING_URI", "sqlite:///mlflow.db"))
    return MlflowClient()


def latest_version(client: MlflowClient) -> str:
    versions = client.search_model_versions(f"name='{MODEL_NAME}'")
    if not versions:
        raise SystemExit(f"No versions of '{MODEL_NAME}' registered. Run: python -m ml.train")
    return str(max(int(v.version) for v in versions))
