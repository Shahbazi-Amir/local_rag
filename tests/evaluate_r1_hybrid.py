"""Compare three independent retrieval arms on the pinned synthetic DEV qrels."""

import argparse
from dataclasses import replace
from hashlib import sha256
import json
from math import log2
from pathlib import Path
from statistics import mean
import sys
from time import perf_counter_ns

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from light_runtime import configure_torch, run_experiment
from knowledge import Document, TextChunk
from knowledge_hybrid import HybridIndex, RRF_K, reciprocal_rank_fusion
from knowledge_snapshot import load_dense_snapshot
from knowledge_sparse import load_sparse_index

REPORTS = ROOT / "docs/reports/execution"
QRELS = REPORTS / "2026-12-14_003_API_PREFLIGHT.json"
CHECKPOINT = REPORTS / "2026-12-14_015_R1_INDEX_RESUME.json"
DEPTHS = (1, 2, 3, 10)
REPEATS = 3


def metrics(found, relevant, k):
    gains = [int(locator in relevant) for locator in found[:k]]
    dcg = sum(gain / log2(rank + 1) for rank, gain in enumerate(gains, 1))
    ideal = sum(1 / log2(rank + 1) for rank in range(1, min(k, len(relevant)) + 1))
    return {"recall": sum(gains) / len(relevant),
            "mrr": next((1 / rank for rank, gain in enumerate(gains, 1) if gain), 0),
            "ndcg": dcg / ideal}


def locator(chunk):
    return f"{chunk.source}:{chunk.line}"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--e5", type=Path, required=True)
    args = parser.parse_args()
    import numpy as np
    configure_torch()
    from sentence_transformers import SentenceTransformer

    qrels_bytes = QRELS.read_bytes()
    dev = json.loads(qrels_bytes)
    checkpoint_bytes = CHECKPOINT.read_bytes()
    checkpoint = json.loads(checkpoint_bytes)
    if dev["split"] != "dev_smoke" or any(not row["id"].startswith("DEV-") for row in dev["cases"]):
        raise ValueError("only the pinned DEV split is supported")
    revision = checkpoint["model_revision"]
    if args.e5.name != revision:
        raise ValueError("encoder snapshot differs from checkpoint")
    path = ROOT / checkpoint["artifact_directory"]
    pins = checkpoint["artifacts"]
    dense = load_dense_snapshot(path / "dense.zip", revision, pins["dense.zip"])
    sparse = load_sparse_index(dense, path / "sparse.json", pins["sparse.json"])
    hybrid = HybridIndex(dense, sparse)
    if dense.manifest["version_sha256"] != checkpoint["membership_sha256"]:
        raise ValueError("membership differs from checkpoint receipt")

    documents = {}
    for name, digest in dev["fixtures"].items():
        raw = (ROOT / "fixtures/m00" / name).read_bytes()
        if sha256(raw).hexdigest() != digest:
            raise ValueError("fixture differs from DEV qrels")
        documents[name] = Document.from_txt(dense.manifest["corpus_id"], name, raw)
    for chunk in dense.chunks:
        doc = documents[chunk.source]
        span = TextChunk.from_span(doc, chunk.start, chunk.end)
        assert (span.id, span.text, doc.content_sha256) == (chunk.id, chunk.quote, chunk.sha256)
        lines = doc.text.splitlines(keepends=True)
        assert 1 <= chunk.line <= len(lines)
        line_start = sum(map(len, lines[:chunk.line - 1]))
        assert line_start <= chunk.start < chunk.end <= line_start + len(lines[chunk.line - 1])

    available = {locator(chunk) for chunk in dense.chunks}
    assert len(available) == len(dense.chunks)
    assert all(set(row["expected_locators"]) <= available for row in dev["cases"])
    # Analytic sanity check with two gold documents, including a miss at the cutoff.
    assert metrics(["other", "gold"], {"gold", "gold2"}, 2) == {
        "recall": 0.5, "mrr": 0.5, "ndcg": 1 / (1 + log2(3)),
    }
    try:
        HybridIndex(dense, replace(sparse, chunks=tuple(reversed(sparse.chunks))))
    except ValueError:
        pass
    else:
        raise AssertionError("mismatched ordering was accepted")
    assert reciprocal_rank_fusion(([(dense.chunks[0], 1)], []), 1)[0][0] == dense.chunks[0]

    candidate_k = len(dense.chunks)
    model = SentenceTransformer(str(args.e5.resolve()), device="cpu",
                                local_files_only=True, trust_remote_code=False)
    arms = {
        "dense": lambda q: next(dense.search(model, revision, [q], candidate_k)),
        "sparse": lambda q: sparse.search(q, candidate_k),
        "hybrid": lambda q: hybrid.search(model, revision, q, candidate_k, candidate_k=candidate_k),
    }
    for retrieve in arms.values():
        retrieve(dev["cases"][0]["question"])

    rows = []
    for case in dev["cases"]:
        runs = {name: {"hits": None, "latency_ms": []} for name in arms}
        names = list(arms)
        for repeat in range(REPEATS):
            for name in names[repeat:] + names[:repeat]:
                start = perf_counter_ns()
                hits = arms[name](case["question"])
                elapsed = (perf_counter_ns() - start) / 1e6
                result = [{"id": chunk.id, "locator": locator(chunk), "score": score}
                          for chunk, score in hits]
                run = runs[name]
                assert run["hits"] is None or run["hits"] == result
                run["hits"] = result
                run["latency_ms"].append(elapsed)
        relevant = set(case["expected_locators"])
        for run in runs.values():
            found = [hit["locator"] for hit in run["hits"]]
            run["metrics"] = ({str(k): metrics(found, relevant, k) for k in DEPTHS}
                              if relevant else None)
        union = {hit["id"] for name in ("dense", "sparse") for hit in runs[name]["hits"]}
        assert {hit["id"] for hit in runs["hybrid"]["hits"]} == union
        rows.append({"id": case["id"], "expected": sorted(relevant), "arms": runs})
    summary = {}
    for name in arms:
        runs = [row["arms"][name] for row in rows]
        samples = [elapsed for run in runs for elapsed in run["latency_ms"]]
        summary[name] = {
            "metrics": {str(k): {metric: mean(run["metrics"][str(k)][metric] for run in runs
                                             if run["metrics"] is not None)
                                  for metric in ("recall", "mrr", "ndcg")} for k in DEPTHS},
            "latency_ms": {"p50": float(np.percentile(samples, 50)),
                           "p95": float(np.percentile(samples, 95)), "n": len(samples)},
            "empty_no_evidence_queries": sum(not row["arms"][name]["hits"] for row in rows
                                             if not row["expected"]),
        }
    print(json.dumps({
        "split": dev["split"], "qrels_sha256": sha256(qrels_bytes).hexdigest(),
        "checkpoint_receipt_sha256": sha256(checkpoint_bytes).hexdigest(),
        "membership_sha256": dense.manifest["version_sha256"], "artifacts": pins,
        "revision": revision, "fixtures": dev["fixtures"], "candidate_k": candidate_k,
        "rrf_k": RRF_K, "latency_repeats": REPEATS, "lineage_checked": len(dense.chunks),
        "answerable": sum(bool(row["expected"]) for row in rows),
        "no_evidence": sum(not row["expected"] for row in rows),
        "summary": summary, "cases": rows,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    raise SystemExit(run_experiment(main))
