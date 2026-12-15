"""Diagnostic DEV and two-corpus delta/rebuild over pinned public project documents."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
from statistics import mean
import subprocess
from tempfile import TemporaryDirectory
from time import perf_counter_ns

from light_runtime import configure_torch, run_experiment
from evaluate_r1_hybrid import ROOT, metrics
from knowledge_dense import build_dense_index
from knowledge_hybrid import HybridIndex
from knowledge_sparse import build_sparse_index, save_sparse_index
from knowledge_snapshot import save_dense_snapshot

BASE = "b6ca7805faba0a3adf2256bfa66542a3f63afb4f"
OLD = "9650796fb125a4935a61e96a571cd73d241d516b"
DOCS = "docs/reports/execution/2026-12-14_"
CORPORA = {
    "project-architecture": (
        ["PROJECT_BRIEF.md", "README.md", "docs/m00/MAC_ASSETS.md"],
        ["PROJECT_BRIEF.md", "README.md", "docs/m00/EXECUTION_PLAN.md"],
    ),
    "project-execution": (
        [DOCS + "013_FA.md", DOCS + "014_FA.md", DOCS + "015_FA.md"],
        [DOCS + "014_FA.md", DOCS + "015_FA.md", DOCS + "016_FA.md"],
    ),
}
QRELS = Path(__file__).with_name("r1_project_docs_dev.json")


class Meter:
    def __init__(self, model):
        self.model = model
        self.rows = 0

    def encode(self, texts, **kwargs):
        self.rows += len(texts)
        return self.model.encode(texts, **kwargs)


def project_files(paths, directory, source_log, old=False):
    directory.mkdir()
    result = []
    for path in paths:
        revision = OLD if old and path == "README.md" else BASE
        spec = f"{revision}:{path}"
        raw = subprocess.check_output(["git", "show", spec], cwd=ROOT)
        dest = directory / (Path(path).stem + ".txt")
        dest.write_bytes(raw)
        source_log.append({"source": path, "revision": revision, "txt": dest.name,
                           "sha256": sha256(raw).hexdigest(),
                           "blob": subprocess.check_output(
                               ["git", "rev-parse", spec], cwd=ROOT, text=True).strip()})
        result.append(dest)
    return result


def judgments(case, dense, raw):
    result = set()
    for source, anchor in case["evidence"]:
        text = raw[source]
        assert text.count(anchor) == 1, (case["id"], source, anchor)
        start = text.index(anchor)
        matched = {chunk.id for chunk in dense.chunks if chunk.source == source
                   and chunk.start <= start and start + len(anchor) <= chunk.end}
        assert matched, (case["id"], source, anchor)
        result.update(matched)
    return result


def evaluate(model, dense, sparse, questions, raw):
    import numpy as np

    hybrid = HybridIndex(dense, sparse)
    rev = dense.model_revision
    arms = {
        "dense": lambda q: next(dense.search(model, rev, [q], 10)),
        "sparse": lambda q: sparse.search(q, 10),
        "hybrid": lambda q: hybrid.search(model, rev, q, 10, candidate_k=10),
    }
    for retrieve in arms.values():
        retrieve(questions[0]["question"])
    rows = []
    for i, case in enumerate(questions):
        gold = judgments(case, dense, raw)
        row = {"id": case["id"], "type": case["type"], "gold": sorted(gold), "arms": {}}
        names = list(arms)
        for name in names[i % 3:] + names[:i % 3]:
            start = perf_counter_ns()
            hits = arms[name](case["question"])
            ms = (perf_counter_ns() - start) / 1e6
            ids = [chunk.id for chunk, _ in hits]
            row["arms"][name] = {
                "hits": [{"id": c.id, "source": c.source, "line": c.line, "score": s}
                         for c, s in hits], "ms": ms,
                "metrics": {str(k): {**metrics(ids, gold, k),
                                     "hit": int(bool(set(ids[:k]) & gold))}
                            for k in (1, 3, 10)} if gold else None,
            }
        rows.append(row)
    summary = {}
    for name in arms:
        runs = [row["arms"][name] for row in rows]
        summary[name] = {
            "p50_ms": float(np.percentile([run["ms"] for run in runs], 50)),
            "p95_ms": float(np.percentile([run["ms"] for run in runs], 95)),
            "no_evidence_nonempty": sum(bool(r["hits"]) for r in runs if r["metrics"] is None),
            "metrics": {str(k): {metric: mean(r["metrics"][str(k)][metric] for r in runs if r["metrics"])
                                 for metric in ("recall", "hit", "mrr", "ndcg")}
                        for k in (1, 3, 10)},
        }
    return {"summary": summary, "cases": rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--e5", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    import numpy as np
    configure_torch()
    from sentence_transformers import SentenceTransformer

    model = SentenceTransformer(str(args.e5.resolve()), device="cpu",
                                local_files_only=True, trust_remote_code=False)
    revision = args.e5.name
    qrels_bytes = QRELS.read_bytes()
    qrels = json.loads(qrels_bytes)
    assert qrels["split"] == "diagnostic_dev"
    args.output.mkdir()
    result = {}
    with TemporaryDirectory() as work:
        for i, (corpus, (before, after)) in enumerate(CORPORA.items()):
            old_sources, sources = [], []
            old_paths = project_files(before, Path(work) / f"{i}-old", old_sources, old=True)
            new_paths = project_files(after, Path(work) / f"{i}-new", sources)
            out = args.output / corpus
            out.mkdir()
            checkpoint = out / "embedding.sqlite3"
            old = build_dense_index(model, revision, corpus, old_paths, checkpoint=checkpoint)
            meter = Meter(model)
            delta = build_dense_index(meter, revision, corpus, new_paths, old, checkpoint=checkpoint)
            full = build_dense_index(model, revision, corpus, new_paths)
            assert full.manifest == delta.manifest
            np.testing.assert_allclose(delta.vectors, full.vectors, atol=1e-6, rtol=0)
            sparse = build_sparse_index(delta, build_sparse_index(old))
            assert sparse.postings == build_sparse_index(full).postings
            old_ids = {c.id for c in old.chunks}
            new_ids = {c.id for c in delta.chunks}
            assert meter.rows == len(new_ids - old_ids)
            assert all(terms.keys() <= new_ids for terms in sparse.postings.values())
            raw = {p.name: p.read_bytes().decode() for p in new_paths}
            for c in delta.chunks:
                assert raw[c.source][c.start:c.end] == c.quote
            questions = qrels["corpora"][corpus]
            evaluation = evaluate(model, delta, sparse, questions, raw)
            result[corpus] = {
                "before": old_sources, "after": sources,
                "before_chunks": len(old_ids), "after_chunks": len(new_ids),
                "added_chunks": meter.rows, "removed_chunks": len(old_ids - new_ids),
                "reused_chunks": len(old_ids & new_ids),
                "max_abs_vector_delta": float(np.max(np.abs(delta.vectors - full.vectors))),
                "manifest": delta.manifest,
                "artifacts": {
                    "dense.zip": save_dense_snapshot(delta, out / "dense.zip"),
                    "sparse.json": save_sparse_index(sparse, out / "sparse.json"),
                    "embedding.sqlite3": sha256(checkpoint.read_bytes()).hexdigest(),
                }, "evaluation": evaluation,
            }
    all_ids = [{r["id"] for r in corpus["manifest"]["members"]} for corpus in result.values()]
    assert not all_ids[0] & all_ids[1]
    print(json.dumps({"base": BASE, "split": qrels["split"], "revision": revision,
                      "qrels_sha256": sha256(qrels_bytes).hexdigest(),
                      "candidate_k": 10, "corpora": result}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    raise SystemExit(run_experiment(main))
