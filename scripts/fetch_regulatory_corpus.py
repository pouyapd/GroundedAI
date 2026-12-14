"""Download the public EU medical-device documents of the regulatory benchmark and check hashes.

    python scripts/fetch_regulatory_corpus.py            # download what is missing
    python scripts/fetch_regulatory_corpus.py --check    # only verify files already downloaded

The documents are Regulation (EU) 2017/745 (from the EU Publications Office) and MDCG guidance
(from health.ec.europa.eu). They are not committed; each manifest pins the exact file by its
SHA-256 hash, so a file replaced upstream (the Commission reuses URLs for revisions) is refused
instead of silently changing the benchmark. Uses only the standard library.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from fetch_nist_corpus import ROOT, fetch_manifests

MANIFESTS = [
    ROOT / "evaluation" / "datasets" / "groundedai-mdr-dev-v1" / "manifest.json",
    ROOT / "evaluation" / "datasets" / "groundedai-mdr-test-v1" / "manifest.json",
    ROOT / "evaluation" / "datasets" / "groundedai-regdocs-dev-v2" / "manifest.json",
    ROOT / "evaluation" / "datasets" / "groundedai-regdocs-dev-v3" / "manifest.json",
    ROOT / "evaluation" / "datasets" / "groundedai-regdocs-dev-v4" / "manifest.json",
    ROOT / "evaluation" / "datasets" / "groundedai-regdocs-dev-v5" / "manifest.json",
    ROOT / "evaluation" / "datasets" / "groundedai-regdocs-test-v2" / "manifest.json",
]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--check", action="store_true", help="verify only, download nothing")
    args = parser.parse_args()
    return 1 if fetch_manifests(MANIFESTS, check_only=args.check) else 0


if __name__ == "__main__":
    sys.exit(main())
