"""Verify presentation form expansion and original citation spans."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from knowledge import normalize_persian
from knowledge_part_index import build_part_index
from knowledge_snapshot import save_dense_snapshot, load_dense_snapshot
from knowledge_sparse import build_sparse_index


def main():
    import numpy as np

    class Encoder:
        def encode(self, texts, **kwargs):
            assert all("کتاب لا" in text for text in texts)
            return np.ones((len(texts), 384), dtype=np.float32)

    raw = "ﻛﺘﺎﺏ ﻻ ۱۲"
    normalized = normalize_persian(raw, "persian.v2")
    assert normalized.text == "کتاب لا ۱۲"
    assert normalized.original_span(5, 7) == (5, 6)
    assert raw[slice(*normalized.original_span(5, 7))] == "ﻻ"
    with TemporaryDirectory() as work:
        source = Path(work) / "one.txt"
        source.write_text(raw, encoding="utf-8")
        dense, rejects = build_part_index(Encoder(), "contract", "forms", [source],
                                          normalization="persian.v2")
        assert not rejects
        snapshot = source.with_suffix(".zip")
        digest = save_dense_snapshot(dense, snapshot)
        loaded = load_dense_snapshot(snapshot, "contract", digest)
        assert loaded.chunks == dense.chunks
        hits = build_sparse_index(loaded).search("کتاب", 1)
        assert hits[0][0].quote == raw and (hits[0][0].start, hits[0][0].end) == (0, len(raw))
        print(json.dumps({"exit": 0, "policy": normalized.policy_version,
                          "ligature_span": normalized.original_span(5, 7),
                          "snapshot_sha256": digest, "original_locator_preserved": True}, indent=2))


if __name__ == "__main__":
    main()
