"""Prepare a blind adjudication pool from four saved retrieval arms."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from knowledge_snapshot import load_dense_snapshot


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    reports = ROOT / "docs/reports/execution"
    sources = {"retrieval": reports / "2026-12-14_017_R1_PROJECT_DEV.json",
               "rerank": reports / "2026-12-14_025_R2_RERANK.json",
               "questions": ROOT / "tests/r1_project_docs_dev.json"}
    raw = {name: path.read_bytes() for name, path in sources.items()}
    digests = {name: sha256(value).hexdigest() for name, value in raw.items()}
    retrieval, rerank, questions = [json.loads(raw[name]) for name in sources]
    if (retrieval["split"] != rerank["split"] or retrieval["split"] != "diagnostic_dev"
            or digests["questions"] != retrieval["qrels_sha256"]
            or digests["retrieval"] != rerank["candidate_receipt_sha256"]):
        raise ValueError("review requires matching, pinned DEV receipts")
    cases, key = [], {}
    for corpus, data in retrieval["corpora"].items():
        indexed = load_dense_snapshot(ROOT / ".m00-runtime/r1-017" / corpus / "dense.zip",
                                       retrieval["revision"], data["artifacts"]["dense.zip"])
        chunks = {chunk.id: chunk for chunk in indexed.chunks}
        prompts = {row["id"]: row["question"] for row in questions["corpora"][corpus]}
        reranked = {row["id"]: row["hits"] for row in rerank["corpora"][corpus]["cases"]}
        for case in data["evaluation"]["cases"]:
            ident = case["id"]
            arms = {name: [hit["id"] for hit in arm["hits"]]
                    for name, arm in case["arms"].items()}
            arms["hybrid_reranker"] = [hit["id"] for hit in reranked[ident]]
            ids = {chunk_id for hits in arms.values() for chunk_id in hits} | set(case["gold"])
            handles = {chunk_id: sha256(f"{ident}:{chunk_id}".encode()).hexdigest()[:16]
                       for chunk_id in ids}
            if len(set(handles.values())) != len(ids):
                raise ValueError("review handle collision")
            rows = []
            for cid in sorted(ids, key=handles.__getitem__):
                chunk = chunks[cid]
                rows.append({"handle": handles[cid], "source": chunk.source, "line": chunk.line,
                             "start": chunk.start, "end": chunk.end, "quote": chunk.quote,
                             "grade": None})
            cases.append({"id": ident, "group": corpus, "question": prompts[ident],
                          "candidates": rows, "question_status": None})
            key[ident] = {"arms": {name: [handles[cid] for cid in hits] for name, hits in arms.items()},
                          "prior_gold": sorted(handles[cid] for cid in case["gold"])}
    args.out.mkdir(mode=0o700)
    for name, obj in (("review.json", {"split": "diagnostic_dev", "cases": cases}),
                      ("private-key.json", key)):
        with (args.out / name).open("x") as f:
            json.dump(obj, f, ensure_ascii=False, indent=2)
            f.write("\n")
    print(json.dumps({"exit": 0, "source_sha256": digests, "cases": len(cases),
                      "pooled_candidates": sum(len(row["candidates"]) for row in cases),
                      "review_sha256": sha256((args.out / "review.json").read_bytes()).hexdigest(),
                      "key_sha256": sha256((args.out / "private-key.json").read_bytes()).hexdigest(),
                      "human_reviews_received": 0, "test_accessed": False}, indent=2))


if __name__ == "__main__":
    main()
