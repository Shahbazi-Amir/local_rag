"""Package only the local review form, blind packets and reviewer instructions."""

import argparse
import json
from pathlib import Path

from build_core import write_bundle

PACKETS = "docs/reports/execution/lr01-review/"
FILES = ("review_portal.py", "generation_review.py", "packaging/REVIEWER_FA.md",
         PACKETS + "DEV_REVIEW.json", PACKETS + "GENERATION_DEV_REVIEW.json",
         PACKETS + "REVIEW_FA.md", PACKETS + "GENERATION_REVIEW_FA.md")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(write_bundle(args.output, FILES), indent=2))


if __name__ == "__main__":
    main()
