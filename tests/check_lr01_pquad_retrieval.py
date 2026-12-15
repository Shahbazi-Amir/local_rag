"""Small, group-disjoint PQuAD validation-derived passage retrieval diagnostic."""

import argparse
import gc
from hashlib import sha256
import json
from pathlib import Path
import resource
from statistics import mean
from tempfile import TemporaryDirectory
from time import perf_counter

from light_runtime import configure_torch, run_experiment
from evaluate_r1_hybrid import ROOT, metrics
from knowledge_dense import build_dense_index
from knowledge_hybrid import reciprocal_rank_fusion
from knowledge_rerank import rerank
from knowledge_sparse import build_sparse_index


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--e5", type=Path, required=True)
    parser.add_argument("--reranker", type=Path, required=True)
    args = parser.parse_args()
    import numpy as np
    configure_torch()
    from sentence_transformers import SentenceTransformer, CrossEncoder

    provenance = json.loads((args.data / "source.json").read_bytes())
    raw = (args.data / "validation.json").read_bytes()
    if sha256(raw).hexdigest() != provenance["sha256"] or provenance["path"] != "Dataset/Validation.json":
        raise ValueError("use only the pinned upstream validation split")
    articles = json.loads(raw)["data"]
    # Fix group selection before inference, without using outcomes or titles by significance.
    selected = sorted(articles, key=lambda a: sha256(a["title"].encode()).hexdigest())[:16]
    assert len({a["title"] for a in selected}) == 16
    questions, excluded = [], 0
    with TemporaryDirectory() as work:
        paths = []
        for i, article in enumerate(selected):
            for j, paragraph in enumerate(article["paragraphs"][:3]):
                context = paragraph["context"]
                name = f"article-{i:02d}-paragraph-{j:02d}.txt"
                path = Path(work) / name
                path.write_bytes(context.encode())
                paths.append(path)
                eligible = sorted(paragraph["qas"], key=lambda q: q["id"])
                for q in eligible:
                    if q["is_impossible"]:
                        excluded += 1
                        continue
                    spans = {(a["answer_start"], a["answer_start"] + len(a["text"]))
                             for a in q["answers"] if a["text"] and
                             context[a["answer_start"]:a["answer_start"] + len(a["text"])] == a["text"]}
                    if not spans:
                        excluded += 1
                        continue
                    if j == 0:
                        questions.append((q["id"], q["question"], name, spans))
                    break
        model = SentenceTransformer(str(args.e5.resolve()), local_files_only=True,
                                    trust_remote_code=False, device="cpu")
        dense = build_dense_index(model, args.e5.name, "pquad-validation-dev", paths)
        sparse = build_sparse_index(dense)
        cases, missing = [], 0
        for ident, question, name, spans in questions:
            gold = {chunk.id for chunk in dense.chunks if chunk.source == name
                    and any(chunk.start <= lo and hi <= chunk.end for lo, hi in spans)}
            if not gold:
                missing += 1
                continue
            started = perf_counter()
            sr = sparse.search(question, 20)
            t_sparse = perf_counter() - started
            started = perf_counter()
            dr = next(dense.search(model, args.e5.name, [question], 20))
            t_dense = perf_counter() - started
            started = perf_counter()
            hi = reciprocal_rank_fusion((dr, sr), 20)
            t_hybrid = t_sparse + t_dense + (perf_counter() - started)
            rankings = {"sparse": sr, "dense": dr, "hybrid": hi}
            cases.append((ident, question, gold, rankings,
                          {"sparse": t_sparse, "dense": t_dense, "hybrid": t_hybrid}))
        del model
        gc.collect()
        cross = CrossEncoder(str(args.reranker.resolve()), max_length=512, local_files_only=True,
                             trust_remote_code=False, device="cpu")
        rows = []
        for ident, question, gold, rankings, latency in cases:
            t0 = perf_counter()
            rankings["hybrid_reranked"] = rerank(question, rankings["hybrid"],
                     lambda pairs: cross.predict(pairs, batch_size=4, show_progress_bar=False), 10)
            latency["hybrid_reranked"] = latency["hybrid"] + perf_counter() - t0
            rows.append({"id": ident, "gold_count": len(gold), "arms": {
                key: {"latency_ms": 1000 * latency[key], **metrics([chunk.id for chunk, _ in hits], gold, 10)}
                for key, hits in rankings.items()}})
    summaries = {key: {metric: mean(r["arms"][key][metric] for r in rows)
                       for metric in ("recall", "mrr", "ndcg")} | {
                           "p50_ms": float(np.percentile([r["arms"][key]["latency_ms"] for r in rows], 50)),
                           "p95_ms": float(np.percentile([r["arms"][key]["latency_ms"] for r in rows], 95))}
                 for key in ("dense", "sparse", "hybrid", "hybrid_reranked")}
    print(json.dumps({"exit": 0, "source": provenance, "groups": len(selected), "passages": len(paths),
                      "chunks": len(dense.chunks), "evaluated": len(rows),
                      "skipped_qa_scans": excluded, "known_answer_without_span_chunk": missing,
                      "candidate_k": 20, "cutoff": 10, "reranker_revision": args.reranker.name,
                      "membership_sha256": dense.manifest["version_sha256"],
                      "peak_rss_bytes_macos": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                      "summary": summaries, "cases": rows, "test_accessed": False}, indent=2))


if __name__ == "__main__":
    raise SystemExit(run_experiment(main))
