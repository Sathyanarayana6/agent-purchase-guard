"""Send a mix of signed agent purchases to the guard without the LLM (load and demo data).

Usage: python -m scripts.simulate [--n 40]
"""

import argparse
import random
import time

import httpx

from agents.tools import GUARD_URL, MERCHANTS, purchase
from guard.models import PurchaseRequest

SCENARIOS = [
    ("c-100", "m-pasta", "dinner-2"),
    ("c-100", "m-greens", "weekly-box"),
    ("c-100", "m-stream", "monthly"),
    ("c-100", "m-sushi", "omakase-2"),  # over confirm threshold -> STEP_UP
    ("c-100", "m-techhub", "laptop-pro"),  # category not allowed -> DECLINE
    ("c-200", "m-skyair", "nyc-chi"),
    ("c-200", "m-techhub", "laptop-pro"),  # big amount vs usual -> ML risk
    ("c-200", "m-giftzone", "bundle-500"),  # injected merchant, gift cards -> DECLINE
    ("c-300", "m-greens", "party-box"),
    ("c-300", "m-fuelup", "fuel-50"),  # fuel not allowed for c-300 -> DECLINE
]


def wait_for_guard() -> None:
    for _ in range(60):
        try:
            if httpx.get(f"{GUARD_URL}/health", timeout=1).status_code == 200:
                return
        except httpx.HTTPError:
            time.sleep(0.5)
    raise SystemExit(f"guard not reachable at {GUARD_URL}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--n", type=int, default=len(SCENARIOS))
    parser.add_argument("--seed", type=int, default=3)
    args = parser.parse_args()
    random.seed(args.seed)
    wait_for_guard()

    scenarios = SCENARIOS + [random.choice(SCENARIOS) for _ in range(max(0, args.n - len(SCENARIOS)))]
    for cardholder, merchant, sku in scenarios[: args.n]:
        d = purchase(cardholder, merchant, sku)
        if "error" in d:
            print("error:", d["error"])
            continue
        print(f"{d['outcome']:8s} {cardholder} {d['merchant']:22s} ${d['amount']:>8,.2f}  {'; '.join(d['reasons'])[:110]}")

    # A request signed with the wrong secret, as a compromised or fake agent would send.
    m = MERCHANTS[0]
    fake = PurchaseRequest(request_id="forged-1", agent_id="shopping-agent-v1", cardholder_id="c-100",
                           merchant_id=m["id"], merchant_name=m["name"], category=m["category"], amount=20.0,
                           signature="0" * 64)
    r = httpx.post(f"{GUARD_URL}/authorize", json=fake.model_dump(), timeout=5).json()
    print(f"{r['outcome']:8s} forged signature                     {'; '.join(r['reasons'])}")
    print(httpx.get(f"{GUARD_URL}/stats", timeout=5).json())


if __name__ == "__main__":
    main()
