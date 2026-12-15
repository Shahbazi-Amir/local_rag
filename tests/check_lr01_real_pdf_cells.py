"""Compare table extraction on a real PDF with visible first-page labels."""

import argparse
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from knowledge import normalize_persian
from knowledge_ingest import ExtractedSource, extract_source
from knowledge_part_index import build_part_index
from knowledge_snapshot import save_dense_snapshot, load_dense_snapshot


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pdf", type=Path, required=True)
    args = parser.parse_args()
    import fitz

    # Transcribed from the first-page image, not from either extractor.
    labels = ["نوع سند", "دامنه", "ساختار", "حاکمیت محتوا", "تحویل"]
    with fitz.open(args.pdf) as pdf:
        legacy = [row[1] for row in pdf[0].find_tables().tables[0].extract()]
    result = extract_source(args.pdf, pdf_tables=True)
    assert isinstance(result, ExtractedSource), result
    cells, bounds = dict(result.parts), dict(result.bounds)
    actual = [cells[f"page:1:table:1:row:{i}:column:2"] for i in range(1, 6)]

    def matches(values):
        return sum(normalize_persian(v, "persian.v2").text == label
                   for v, label in zip(values, labels, strict=True))
    assert matches(legacy) == 0 and matches(actual) == 5
    assert all(bounds[f"page:1:table:1:row:{i}:column:2"][0] >
               bounds[f"page:1:table:1:row:{i}:column:1"][0] for i in range(1, 6))
    import numpy as np

    class Encoder:
        def encode(self, texts, **kwargs):
            return np.ones((len(texts), 384), dtype=np.float32)

    dense, rejected = build_part_index(Encoder(), "contract", "cell-regression", [args.pdf],
                                       pdf_tables=True, normalization="persian.v2")
    assert not rejected
    with TemporaryDirectory() as work:
        snapshot = Path(work) / "cells.zip"
        digest = save_dense_snapshot(dense, snapshot)
        assert load_dense_snapshot(snapshot, "contract", digest).chunks == dense.chunks
    # Mixed runs in the left column still need adjudication; don't hide that gap.
    print(json.dumps({"exit": 0, "source_sha256": result.source_sha256,
                      "extractor": result.extractor, "visual_labels": len(labels),
                      "legacy_exact": matches(legacy), "native_box_exact": matches(actual),
                      "geometry_verified": 5, "snapshot_chunks": len(dense.chunks),
                      "snapshot_sha256": digest, "mixed_run_accuracy": "NOT_MEASURED",
                      "independent_human_review": False}, indent=2))


if __name__ == "__main__":
    main()
