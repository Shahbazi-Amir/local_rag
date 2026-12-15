"""Exercise a hard process stop, checkpoint resume and shared Dense/BM25 membership."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from light_runtime import configure_torch, run_experiment
from knowledge_dense import build_dense_index
from knowledge_snapshot import load_dense_snapshot, save_dense_snapshot
from knowledge_sparse import build_sparse_index, load_sparse_index, save_sparse_index

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = sorted((ROOT / "fixtures/m00").glob("*.txt"))


class Meter:
    def __init__(self, model, interrupt=False):
        self.model = model
        self.interrupt = interrupt
        self.rows = 0

    def encode(self, inputs, **options):
        if self.interrupt and self.rows:
            os._exit(73)
        self.rows += len(inputs)
        return self.model.encode(inputs, **options)


def expect_mismatch(operation, phrase):
    try:
        operation()
    except ValueError as exc:
        assert phrase in str(exc), exc
    else:
        raise AssertionError("invalid artifact was accepted")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--e5", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--interrupt", action="store_true")
    args = parser.parse_args()
    import numpy as np
    configure_torch()
    from sentence_transformers import SentenceTransformer

    model = SentenceTransformer(str(args.e5.resolve()), device="cpu",
                                local_files_only=True, trust_remote_code=False)
    revision = args.e5.name
    output = args.output.resolve()
    ledger = output / "embedding.sqlite3"
    options = dict(checkpoint=ledger, batch_size=2)
    if args.interrupt:
        build_dense_index(Meter(model, True), revision, "synthetic-dev", FIXTURES, **options)
        raise AssertionError("planned interruption did not occur")

    output.mkdir()
    child = subprocess.run([sys.executable, "-B", __file__, "--e5", str(args.e5),
                            "--output", str(output), "--interrupt"])
    assert child.returncode == 73
    meter = Meter(model)
    dense = build_dense_index(meter, revision, "synthetic-dev", FIXTURES, **options)
    assert meter.rows == len(dense.chunks) - 2
    cached = build_dense_index(None, revision, "synthetic-dev", FIXTURES, **options)
    np.testing.assert_array_equal(cached.vectors, dense.vectors)
    old_receipt = json.loads((ROOT / "docs/reports/execution/"
                              "2026-12-14_014_R1_DENSE_SNAPSHOT.json").read_bytes())
    old_pin = old_receipt["local_checkpoint"]
    old = load_dense_snapshot(ROOT / old_pin["path"], revision, old_pin["sha256"])
    assert dense.manifest == old.manifest
    max_error = float(np.max(np.abs(dense.vectors - old.vectors)))
    np.testing.assert_allclose(dense.vectors, old.vectors, atol=1e-6, rtol=0)

    sparse = build_sparse_index(dense)
    dense_path, sparse_path = output / "dense.zip", output / "sparse.json"
    dense_sha = save_dense_snapshot(dense, dense_path)
    sparse_sha = save_sparse_index(sparse, sparse_path)
    restored = load_dense_snapshot(dense_path, revision, dense_sha)
    restored_sparse = load_sparse_index(restored, sparse_path, sparse_sha)
    assert restored_sparse.postings == sparse.postings
    queries = ["کتابخانه", "باغ", "ژئوفیزیک"]
    lexical = [restored_sparse.search(query, 3) for query in queries]
    assert [hits[0][0].source for hits in lexical[:2]] == ["library.txt", "garden.txt"]
    assert lexical[2] == []
    with TemporaryDirectory() as temp:
        replacement = Path(temp) / "library.txt"
        replacement.write_text("آزمایشگاه روز دوشنبه باز است.", encoding="utf-8")
        updated = build_dense_index(model, revision, "synthetic-dev", [replacement],
                                    restored, **options)
        updated_sparse = build_sparse_index(updated, restored_sparse)
        assert updated_sparse.postings == build_sparse_index(updated).postings
        assert updated_sparse.search("آزمایشگاه", 3)[0][0].source == "library.txt"
        assert not updated_sparse.search("باغ کتابخانه", 3)
        expect_mismatch(lambda: load_sparse_index(updated, sparse_path, sparse_sha),
                        "differs from Dense membership")
        other = build_dense_index(model, revision, "second-corpus", [replacement], **options)
        assert not ({c.id for c in other.chunks} & {c.id for c in updated.chunks})
        assert build_sparse_index(other).search("آزمایشگاه", 1)[0][0] == other.chunks[0]

    corrupt = output / "corrupt-test.sqlite3"
    with sqlite3.connect(ledger) as source, sqlite3.connect(corrupt) as target:
        source.backup(target)
        target.execute("UPDATE embedding_batches_v1 SET vectors = X'00'")
    expect_mismatch(lambda: build_dense_index(None, revision, "synthetic-dev", FIXTURES,
                                              checkpoint=corrupt, batch_size=2), "SHA-256")
    corrupt.unlink()
    print(json.dumps({
        "model_revision": revision, "membership_sha256": dense.manifest["version_sha256"],
        "encoder_rows_after_interrupt": meter.rows, "rows_committed_before_interrupt": 2,
        "resume_without_encoding_rows": len(cached.chunks), "interrupted_process_exit": 73,
        "max_abs_error_vs_014": max_error,
        "sparse_expected_top1_matches": 2, "sparse_zero_overlap_empty": 1,
        "sparse_delta_matches_rebuild": True, "distinct_corpora": 2,
        "negative_checks": ["sparse_membership_mismatch", "corrupt_embedding_batch"],
        "artifacts": {path.name: sha256(path.read_bytes()).hexdigest()
                      for path in (dense_path, sparse_path, ledger)},
    }, indent=2))


if __name__ == "__main__":
    raise SystemExit(run_experiment(main))
