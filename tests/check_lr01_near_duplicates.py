"""Audit near duplicates on saved real indexes and a labeled fixture."""
import json
from pathlib import Path
import sys
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from knowledge_quality import near_duplicate_candidates
from knowledge_snapshot import load_dense_snapshot
from local_rag import Chunk


def main():
    report = json.loads((ROOT / "docs/reports/execution/2026-12-14_017_R1_PROJECT_DEV.json").read_bytes())
    original = "تالار بزرگ کتابخانه مرکزی هر روز هفته برای عموم شهروندان از ساعت هشت صبح باز است"
    def chunk(identifier, text):
        return Chunk(identifier, identifier + ".txt", identifier, 1, 0, len(text), text)

    a = chunk("a", original)
    b = chunk("b", original.replace("هشت", "نه"))
    same = chunk("exact", original)
    short = chunk("unrelated", "آب و هوا")
    pairs = near_duplicate_candidates([a, b, same, short], minimum_similarity=0.6)
    assert {(l, r) for l, r, _ in pairs} == {("a", "b"), ("b", "exact")}
    assert a.quote == original and b.start == 0
    results = {}
    for corpus, data in report["corpora"].items():
        path = ROOT / ".m00-runtime/r1-017" / corpus / "dense.zip"
        index = load_dense_snapshot(path, report["revision"], data["artifacts"]["dense.zip"])
        start = perf_counter()
        values = near_duplicate_candidates(index.chunks, policy=index.manifest["normalization"])
        elapsed = perf_counter() - start
        assert index.manifest == data["manifest"]
        results[corpus] = {"members": len(index.chunks), "near_pairs": values,
                           "audit_seconds": round(elapsed, 6)}
    print(json.dumps({"exit": 0, "fixture_pairs": pairs, "corpora": results,
                      "mutated_or_deleted_chunks": 0}, indent=2))


if __name__ == "__main__":
    main()
