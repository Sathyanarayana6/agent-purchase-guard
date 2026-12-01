"""Generate synthetic card transactions with a fraud label.

Synthetic on purpose: public datasets (e.g. ULB credit card fraud) use anonymised
PCA columns, so a model trained on them cannot explain its decisions in plain words.

Usage: python -m ml.generate_data --rows 200000 --seed 7
"""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from ml.features import CATEGORIES, FEATURES

DATA_DIR = Path("data")

# Share of purchases per category, and how much each one raises fraud risk (log-odds).
CATEGORY_MIX = [0.30, 0.20, 0.08, 0.10, 0.04, 0.02, 0.14, 0.12]
CATEGORY_RISK = [0.0, 0.2, 0.9, 1.3, 2.8, 3.0, 0.3, 0.0]
CATEGORY_TYPICAL_AMOUNT = [60, 45, 400, 300, 100, 500, 15, 50]


def generate(rows: int, seed: int, drift: float = 0.0) -> pd.DataFrame:
    """Return a dataframe of transactions. `drift` > 0 shifts behaviour (used for drift demos)."""
    rng = np.random.default_rng(seed)

    category = rng.choice(len(CATEGORIES), size=rows, p=CATEGORY_MIX)
    typical = np.array(CATEGORY_TYPICAL_AMOUNT)[category]
    usual_amount = typical * rng.lognormal(0, 0.3, rows)
    amount_ratio = rng.lognormal(0.0 + drift, 0.55, rows)
    amount = np.round(usual_amount * amount_ratio, 2)

    hour = rng.choice(24, size=rows, p=_hour_mix())
    is_new_merchant = rng.binomial(1, 0.18 + drift * 0.1, rows)
    txn_last_hour = rng.poisson(0.4 + drift, rows)
    is_agent = rng.binomial(1, 0.25 + drift * 0.2, rows)
    is_foreign = rng.binomial(1, 0.05, rows)

    logit = (
        -7.0
        + 2.2 * np.log(amount_ratio).clip(min=0)
        + np.array(CATEGORY_RISK)[category]
        + 1.8 * is_new_merchant
        + 0.8 * txn_last_hour
        + 1.8 * is_foreign
        + 1.3 * ((hour >= 0) & (hour <= 5))
        + 0.3 * is_agent
        + 0.6 * is_agent * is_new_merchant  # agents tricked into new merchants
        + rng.normal(0, 0.4, rows)
    )
    is_fraud = rng.binomial(1, 1 / (1 + np.exp(-logit)))

    df = pd.DataFrame(
        {
            "amount": amount,
            "amount_ratio": np.round(amount_ratio, 3),
            "category": category,
            "hour": hour,
            "is_new_merchant": is_new_merchant,
            "txn_last_hour": txn_last_hour,
            "is_agent": is_agent,
            "is_foreign": is_foreign,
            "is_fraud": is_fraud,
        }
    )
    return df[FEATURES + ["is_fraud"]]


def _hour_mix() -> np.ndarray:
    weights = np.array([1, 0.6, 0.4, 0.3, 0.3, 0.5, 1.5, 3, 4, 5, 5, 6, 7, 6, 5, 5, 5, 6, 7, 7, 6, 4, 3, 2])
    return weights / weights.sum()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--rows", type=int, default=200_000)
    parser.add_argument("--seed", type=int, default=7)
    args = parser.parse_args()

    DATA_DIR.mkdir(exist_ok=True)
    df = generate(args.rows, args.seed)
    split = int(len(df) * 0.8)
    df.iloc[:split].to_csv(DATA_DIR / "train.csv", index=False)
    df.iloc[split:].to_csv(DATA_DIR / "test.csv", index=False)
    # "Production" traffic with behaviour drift, for the drift report.
    generate(20_000, args.seed + 1, drift=0.4).to_csv(DATA_DIR / "live_drifted.csv", index=False)

    print(f"rows={len(df)} fraud_rate={df.is_fraud.mean():.3%} -> {DATA_DIR}/train.csv, test.csv, live_drifted.csv")


if __name__ == "__main__":
    main()
