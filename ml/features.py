"""Feature definitions shared by training, scoring, and reason codes."""

CATEGORIES = [
    "grocery",
    "dining",
    "travel",
    "electronics",
    "gift_cards",
    "crypto",
    "subscriptions",
    "fuel",
]
CATEGORY_INDEX = {name: i for i, name in enumerate(CATEGORIES)}

FEATURES = [
    "amount",
    "amount_ratio",  # amount / cardholder's usual purchase amount
    "category",  # integer code from CATEGORIES
    "hour",  # 0-23, local time
    "is_new_merchant",  # 0/1, first purchase at this merchant
    "txn_last_hour",  # purchases on this card in the last hour
    "is_agent",  # 0/1, made by an AI agent rather than a person
    "is_foreign",  # 0/1, outside the cardholder's home country
]
CATEGORICAL_MASK = [f == "category" for f in FEATURES]

# Value each feature is reset to when working out which features pushed the score up.
BASELINE = {
    "amount_ratio": 1.0,
    "category": CATEGORY_INDEX["grocery"],
    "hour": 14,
    "is_new_merchant": 0,
    "txn_last_hour": 0,
    "is_foreign": 0,
}

REASON_TEXT = {
    "amount_ratio": "amount is {amount_ratio:.1f}x this cardholder's usual purchase",
    "category": "merchant category '{category_name}' raises the risk",
    "hour": "purchase at an unusual hour ({hour}:00)",
    "is_new_merchant": "first purchase at this merchant",
    "txn_last_hour": "{txn_last_hour} purchases on this card in the last hour",
    "is_foreign": "purchase outside the cardholder's home country",
}
