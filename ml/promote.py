"""Point the 'production' alias at a model version that passed the evaluation gate.

Usage: python -m ml.promote [--version N]
The scorer loads models:/fraud-scorer@production, so promotion needs no code change.
"""

import argparse

from ml.registry import MODEL_NAME, PRODUCTION_ALIAS, latest_version, setup


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--version")
    args = parser.parse_args()

    client = setup()
    version = args.version or latest_version(client)
    tags = client.get_model_version(MODEL_NAME, version).tags
    if tags.get("gate") != "passed":
        raise SystemExit(f"version {version} has gate={tags.get('gate', 'not evaluated')}; run python -m ml.evaluate first")

    client.set_registered_model_alias(MODEL_NAME, PRODUCTION_ALIAS, version)
    print(f"{MODEL_NAME}@{PRODUCTION_ALIAS} -> version {version}")


if __name__ == "__main__":
    main()
