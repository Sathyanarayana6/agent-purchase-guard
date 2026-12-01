"""Plain-English reason codes for a fraud score.

For each feature, reset it to a normal value (BASELINE) and re-score. The features whose
reset lowers the score the most are the ones that pushed it up. One batched predict call.
"""

import pandas as pd

from ml.features import BASELINE, CATEGORIES, FEATURES, REASON_TEXT


def score_with_reasons(model, txn: dict, top_n: int = 3, min_effect: float = 0.005) -> tuple[float, list[dict]]:
    rows = [txn]
    changed = []
    for feature, normal in BASELINE.items():
        if txn[feature] != normal:
            rows.append({**txn, feature: normal})
            changed.append(feature)

    scores = model.predict_proba(pd.DataFrame(rows, columns=FEATURES))[:, 1]
    score = float(scores[0])

    effects = sorted(
        ((feature, score - float(s)) for feature, s in zip(changed, scores[1:])),
        key=lambda item: item[1],
        reverse=True,
    )
    values = {**txn, "category_name": CATEGORIES[int(txn["category"])]}
    reasons = [
        {"feature": f, "effect": round(e, 4), "text": REASON_TEXT[f].format(**values)}
        for f, e in effects[:top_n]
        if e >= min_effect
    ]
    return score, reasons
