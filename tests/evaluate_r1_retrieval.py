"""Evaluate R1 TXT retrieval on existing synthetic DEV qrels, without generation."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import resource
import sys
from time import monotonic

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from light_runtime import configure_torch, run_experiment
from knowledge_retrieval import prepare_txt, retrieve_txt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--e5", type=Path, required=True)
    args = parser.parse_args()
    if not (args.e5 / "model.safetensors").is_file():
        parser.error("--e5 must identify a local E5 snapshot")
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    configure_torch()
    from sentence_transformers import SentenceTransformer

    start = monotonic()
    manifest = json.loads((ROOT / "docs/reports/execution/2026-12-14_003_API_PREFLIGHT.json")
                          .read_bytes())
    files = sorted((ROOT / "fixtures/m00").glob("*.txt"))
    if {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in files} != manifest["fixtures"]:
        raise ValueError("fixture hashes differ from the DEV manifest")
    prepared = prepare_txt("synthetic-dev", files)
    model = SentenceTransformer(str(args.e5.resolve()), device="cpu",
                                local_files_only=True, trust_remote_code=False)
    cases = manifest["cases"]
    ranked = retrieve_txt(model, prepared, [row["question"] for row in cases], 3)
    results, recalls, reciprocal, complete = [], [], [], 0
    for row, hits in zip(cases, ranked, strict=True):
        expected = set(row["expected_locators"])
        found = [f"{chunk.source}:{chunk.line}" for chunk, _ in hits]
        if expected:
            recalls.append([len(expected.intersection(found[:k])) / len(expected)
                            for k in (1, 2, 3)])
            reciprocal.append(next((1 / rank for rank, loc in enumerate(found, 1)
                                    if loc in expected), 0))
            complete += expected.issubset(found)
        results.append({"case": row["id"], "expected": sorted(expected),
                        "hits": [{"locator": loc, "score": item[1]}
                                 for loc, item in zip(found, hits, strict=True)]})
    summary = {
        "split": manifest["split"], "e5_snapshot": args.e5.name,
        "fixtures": manifest["fixtures"], "chunks": len(prepared),
        "answerable_cases": len(recalls), "no_evidence_cases": len(cases) - len(recalls),
        "recall_at_1_2_3": [sum(values) / len(recalls) for values in zip(*recalls, strict=True)],
        "mrr_at_3": sum(reciprocal) / len(reciprocal),
        "all_gold_present_at_3": complete,
        "elapsed_seconds_after_import": round(monotonic() - start, 3),
        "peak_rss_bytes_macos": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        "results": results,
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    raise SystemExit(run_experiment(main))
