"""Measure fixed DEV candidate coverage separately from fusion cutoff."""
import argparse
import json
from hashlib import sha256
from pathlib import Path
from statistics import mean

from light_runtime import configure_torch, run_experiment
from evaluate_r1_hybrid import ROOT, metrics
from knowledge_snapshot import load_dense_snapshot
from knowledge_sparse import load_sparse_index
from knowledge_hybrid import reciprocal_rank_fusion


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--e5", type=Path, required=True)
    args = parser.parse_args()
    configure_torch()
    from sentence_transformers import SentenceTransformer

    receipt = json.loads((ROOT / "docs/reports/execution/2026-12-14_017_R1_PROJECT_DEV.json").read_bytes())
    raw = (ROOT / "tests/r1_project_docs_dev.json").read_bytes()
    assert sha256(raw).hexdigest() == receipt["qrels_sha256"]
    qrels = json.loads(raw)["corpora"]
    assert args.e5.name == receipt["revision"]
    model = SentenceTransformer(str(args.e5.resolve()), local_files_only=True,
                                trust_remote_code=False, device="cpu")
    result = {}
    for corpus, data in receipt["corpora"].items():
        path = ROOT / ".m00-runtime/r1-017" / corpus
        dense = load_dense_snapshot(path / "dense.zip", receipt["revision"], data["artifacts"]["dense.zip"])
        sparse = load_sparse_index(dense, path / "sparse.json", data["artifacts"]["sparse.json"])
        questions = {q["id"]: q["question"] for q in qrels[corpus]}
        cases = []
        for row in data["evaluation"]["cases"]:
            if not row["gold"]:
                continue
            q = questions[row["id"]]
            dr = next(dense.search(model, receipt["revision"], [q], 30))
            sr = sparse.search(q, 30)
            gold = set(row["gold"])
            scores = {}
            for depth in (10, 20, 30):
                inputs = dr[:depth], sr[:depth]
                union = {c.id for arm in inputs for c, _ in arm}
                for constant in (10, 60):
                    fused = [c.id for c, _ in reciprocal_rank_fusion(inputs, 10, rank_constant=constant)]
                    scores[f"{depth}/{constant}"] = {
                        **metrics(fused, gold, 10),
                        "union_recall": len(gold & union) / len(gold),
                    }
            cases.append({"id": row["id"], "scores": scores})
        result[corpus] = {"cases": cases, "summary": {
            cfg: {key: mean(row["scores"][cfg][key] for row in cases)
                  for key in ("recall", "ndcg", "union_recall")}
            for cfg in cases[0]["scores"]
        }}
    print(json.dumps({"exit": 0, "qrels_sha256": receipt["qrels_sha256"],
                      "revision": receipt["revision"], "corpora": result}, indent=2))


if __name__ == "__main__":
    raise SystemExit(run_experiment(main))
