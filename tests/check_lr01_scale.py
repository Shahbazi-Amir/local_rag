"""Measure two disjoint public project-document indexes at the available scale."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import resource
import subprocess
import sys
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from light_runtime import configure_torch, run_experiment
from knowledge_dense import build_dense_index
from knowledge_snapshot import load_dense_snapshot, save_dense_snapshot
from knowledge_sparse import build_sparse_index, load_sparse_index, save_sparse_index


BASE = "e879fd7"
GROUPS = {
    "engineering": ("docs/management/", "docs/m00/", "docs/reports/supervision/"),
    "execution": ("docs/reports/execution/",),
}


class Meter:
    def __init__(self, encoder):
        self.encoder = encoder
        self.rows = 0

    def encode(self, texts, **kwargs):
        self.rows += len(texts)
        return self.encoder.encode(texts, **kwargs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--e5", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    import numpy as np
    configure_torch()
    from sentence_transformers import SentenceTransformer

    model = SentenceTransformer(str(args.e5.resolve()), local_files_only=True,
                                trust_remote_code=False, device="cpu")
    tracked = subprocess.check_output(["git", "ls-tree", "-r", "--name-only", BASE], cwd=ROOT,
                                      text=True).splitlines()
    args.out.mkdir(mode=0o700)
    summary = {}
    seen = set()
    for corpus, prefixes in GROUPS.items():
        paths = [p for p in tracked if p.startswith(prefixes) and p.endswith(".md")
                 and "/lr01-review/" not in p]
        workspace = args.out / corpus
        workspace.mkdir()
        sources = []
        source_dir = workspace / "sources"
        source_dir.mkdir()
        files = []
        for path in paths:
            raw = subprocess.check_output(["git", "show", f"{BASE}:{path}"], cwd=ROOT)
            name = path.replace("/", "_") + ".txt"
            dest = source_dir / name
            dest.write_bytes(raw)
            files.append(dest)
            sources.append({"path": path, "sha256": sha256(raw).hexdigest(),
                            "blob": subprocess.check_output(
                                ["git", "rev-parse", f"{BASE}:{path}"], cwd=ROOT, text=True).strip(),
                            "bytes": len(raw)})
        assert len(files) >= 10
        revision = args.e5.name
        db = workspace / "embedding.sqlite3"
        meter = Meter(model)
        start = perf_counter()
        old = build_dense_index(meter, revision, corpus, files[:-1], checkpoint=db)
        baseline_seconds = perf_counter() - start
        dp, sp = workspace / "old.zip", workspace / "old-sparse.json"
        dense_pin = save_dense_snapshot(old, dp)
        sparse_pin = save_sparse_index(build_sparse_index(old), sp)
        restored = load_dense_snapshot(dp, revision, dense_pin)
        sparse_before = load_sparse_index(restored, sp, sparse_pin)

        # Add one authentic document and withdraw a different one; preserve shared bytes.
        updated_files = files[1:]
        incremental = Meter(model)
        start = perf_counter()
        candidate = build_dense_index(incremental, revision, corpus, updated_files,
                                      restored, checkpoint=db)
        candidate_sparse = build_sparse_index(candidate, sparse_before)
        delta_seconds = perf_counter() - start
        start = perf_counter()
        full = build_dense_index(model, revision, corpus, updated_files)
        rebuilt_sparse = build_sparse_index(full)
        full_seconds = perf_counter() - start
        assert candidate.manifest == full.manifest and candidate_sparse.postings == rebuilt_sparse.postings
        np.testing.assert_allclose(candidate.vectors, full.vectors, atol=1e-6, rtol=0)
        ids = {c.id for c in candidate.chunks}
        shared = ids & {c.id for c in old.chunks}
        assert not ids & seen and incremental.rows == len(ids - shared)
        seen.update(ids)
        source_text = {p.name: p.read_bytes().decode() for p in updated_files}
        assert all(source_text[c.source][c.start:c.end] == c.quote for c in candidate.chunks)
        new_dense, new_sparse = workspace / "dense.zip", workspace / "sparse.json"
        a = save_dense_snapshot(candidate, new_dense)
        b = save_sparse_index(candidate_sparse, new_sparse)
        reopened = load_dense_snapshot(new_dense, revision, a)
        assert load_sparse_index(reopened, new_sparse, b).postings == candidate_sparse.postings
        summary[corpus] = {
            "sources": sources, "documents_before": len(files) - 1, "documents_after": len(updated_files),
            "add": paths[-1], "withdraw": paths[0], "before_chunks": len(old.chunks),
            "after_chunks": len(ids), "reused_chunks": len(shared), "encoded_on_update": incremental.rows,
            "original_build_seconds": baseline_seconds, "delta_seconds": delta_seconds,
            "full_rebuild_seconds": full_seconds,
            "max_abs_vector_difference": float(np.max(np.abs(candidate.vectors - full.vectors))),
            "membership_sha256": candidate.manifest["version_sha256"],
            "artifact_sha256": {"dense.zip": a, "sparse.json": b},
            "artifact_bytes": {p.name: p.stat().st_size for p in (db, new_dense, new_sparse)},
            "validated_original_locators": len(ids),
        }
    print(json.dumps({"exit": 0, "source_commit": BASE, "encoder_revision": args.e5.name,
                      "peak_rss_bytes_macos": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                      "data": "public Local RAG project documentation", "corpora": summary},
                     indent=2))


if __name__ == "__main__":
    raise SystemExit(run_experiment(main))
