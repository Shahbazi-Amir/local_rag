"""Rerank saved DEV candidates without recomputing retrieval or touching Test."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
from statistics import mean
from time import perf_counter_ns

from light_runtime import BATCH_SIZE, configure_torch, run_experiment
from evaluate_r1_hybrid import ROOT, metrics
from knowledge_rerank import rerank
from knowledge_snapshot import load_dense_snapshot


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", type=Path, required=True)
    args = parser.parse_args()
    import numpy as np
    configure_torch()
    from sentence_transformers import CrossEncoder

    receipt_path = ROOT / "docs/reports/execution/2026-12-14_017_R1_PROJECT_DEV.json"
    receipt_bytes = receipt_path.read_bytes()
    receipt = json.loads(receipt_bytes)
    assert receipt["split"] == "diagnostic_dev"
    qrels_bytes = (ROOT / "tests/r1_project_docs_dev.json").read_bytes()
    assert sha256(qrels_bytes).hexdigest() == receipt["qrels_sha256"]
    qrels = json.loads(qrels_bytes)["corpora"]
    model = CrossEncoder(str(args.model.resolve()), device="cpu", max_length=512,
                         local_files_only=True, trust_remote_code=False)

    def score(pairs):
        return model.predict(pairs, batch_size=BATCH_SIZE, show_progress_bar=False)

    out = {}
    for corpus, data in receipt["corpora"].items():
        dense = load_dense_snapshot(ROOT / ".m00-runtime/r1-017" / corpus / "dense.zip",
                                    receipt["revision"], data["artifacts"]["dense.zip"])
        assert dense.manifest == data["manifest"]
        chunks = {c.id: c for c in dense.chunks}
        questions = {row["id"]: row["question"] for row in qrels[corpus]}
        cases = data["evaluation"]["cases"]
        warm = cases[0]
        score([(questions[warm["id"]], chunks[warm["arms"]["hybrid"]["hits"][0]["id"]].quote)])
        ranks = []
        for row in cases:
            gold = set(row["gold"])
            hits = row["arms"]["hybrid"]["hits"]
            start = perf_counter_ns()
            ranked = rerank(questions[row["id"]], [(chunks[h["id"]], h["score"]) for h in hits],
                            score, 10)
            ms = (perf_counter_ns() - start) / 1e6
            ids = [chunk.id for chunk, _ in ranked]
            assert set(ids) == {h["id"] for h in hits}
            ranks.append({"id": row["id"], "rerank_ms": ms, "gold": sorted(gold),
                          "hits": [{"id": c.id, "score": s} for c, s in ranked],
                          "before": row["arms"]["hybrid"]["metrics"],
                          "after": {str(k): {**metrics(ids, gold, k),
                                             "hit": int(bool(set(ids[:k]) & gold))}
                                    for k in (1, 3, 10)} if gold else None})
        summary = {phase: {str(k): {metric: mean(r[phase][str(k)][metric] for r in ranks if r[phase])
                                   for metric in ("recall", "hit", "mrr", "ndcg")}
                           for k in (1, 3, 10)} for phase in ("before", "after")}
        timings = [r["rerank_ms"] for r in ranks]
        out[corpus] = {"summary": summary, "cases": ranks,
                       "p50_ms": float(np.percentile(timings, 50)),
                       "p95_ms": float(np.percentile(timings, 95))}
    print(json.dumps({"exit": 0, "split": receipt["split"], "model_revision": args.model.name,
                      "candidate_receipt_sha256": sha256(receipt_bytes).hexdigest(),
                      "qrels_sha256": receipt["qrels_sha256"], "corpora": out}, indent=2))


if __name__ == "__main__":
    raise SystemExit(run_experiment(main))
