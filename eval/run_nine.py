"""Offline public recomputation. Neither flag sends requests or executes CAD."""

import argparse
import json


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--verify", action="store_true", required=True)
    p.add_argument(
        "--host",
        action="store_true",
        help="Also check sealed local choices and label permutation",
    )
    options = p.parse_args()
    from nine.verify import verify, verify_host

    print(json.dumps(verify(), indent=2))
    if options.host:
        print(json.dumps(verify_host(), indent=2))


if __name__ == "__main__":
    main()
