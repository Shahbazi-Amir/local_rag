"""Verify extracted locators and exact-input dedup through real E5 and snapshots."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from light_runtime import configure_torch, run_experiment
from knowledge_hybrid import HybridIndex
from knowledge_ingest import extract_source
from knowledge_part_index import build_part_index
from knowledge_snapshot import load_dense_snapshot, save_dense_snapshot
from knowledge_sparse import build_sparse_index, load_sparse_index, save_sparse_index


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--e5", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    configure_torch()
    from sentence_transformers import SentenceTransformer

    model = SentenceTransformer(str(args.e5.resolve()), device="cpu",
                                local_files_only=True, trust_remote_code=False)

    class Meter:
        rows = 0

        def encode(self, texts, **kwargs):
            self.rows += len(texts)
            return model.encode(texts, **kwargs)

    meter = Meter()
    revision = args.e5.name
    args.output.mkdir()
    with TemporaryDirectory() as work:
        root = Path(work)
        html, csv, invalid = [root / n for n in ("sample.html", "sample.csv", "broken.pdf")]
        paragraph = "کتابخانهٔ محله هر روز باز است."
        html.write_text(f"<p>{paragraph}</p><p>ساعت کار از نه صبح است.</p>", encoding="utf-8")
        csv.write_text(f"{paragraph},مرکز اسناد", encoding="utf-8")
        invalid.write_bytes(b"broken")
        paths = [html, csv, invalid]
        db = args.output / "embedding.sqlite3"
        dense, rejects = build_part_index(meter, revision, "mixed-dev", paths, checkpoint=db)
        assert len(dense.chunks) == 4 and meter.rows == 3
        assert [(r.source, r.reason) for r in rejects] == [("broken.pdf", "invalid_document")]
        originals = {p.name: dict(extract_source(p).parts) for p in (html, csv)}
        for chunk in dense.chunks:
            assert originals[chunk.source][chunk.part][chunk.start:chunk.end] == chunk.quote
        path = args.output / "dense.zip"
        digest = save_dense_snapshot(dense, path)
        restored = load_dense_snapshot(path, revision, digest)
        assert restored.chunks == dense.chunks
        sparse_path = args.output / "sparse.json"
        sparse_sha = save_sparse_index(build_sparse_index(dense), sparse_path)
        sparse = load_sparse_index(restored, sparse_path, sparse_sha)
        hits = HybridIndex(restored, sparse).search(model, revision, "کتابخانهٔ محله", 4,
                                                   candidate_k=4)
        assert {chunk.part for chunk, _ in hits if chunk.quote == paragraph} == {
            "row:1:column:1", "block:1",
        }
        cached, _ = build_part_index(None, revision, "mixed-dev", paths, checkpoint=db)
        assert cached.manifest == dense.manifest
        print(json.dumps({"exit": 0, "revision": revision, "chunks": len(dense.chunks),
                          "encoder_rows": meter.rows, "quarantined": len(rejects),
                          "retrieved_duplicate_locators": 2, "manifest": dense.manifest,
                          "artifacts": {"dense.zip": digest, "sparse.json": sparse_sha,
                                        db.name: sha256(db.read_bytes()).hexdigest()}},
                         ensure_ascii=False, indent=2))


if __name__ == "__main__":
    raise SystemExit(run_experiment(main))
