"""Score a returned, independently labeled DEV packet against the frozen pool."""
import argparse
from hashlib import sha256
import json
from statistics import mean

from evaluate_r1_hybrid import metrics


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--packet", type=argparse.FileType("rb"), required=True)
    parser.add_argument("--key", type=argparse.FileType("rb"), required=True)
    parser.add_argument("--receipt", type=argparse.FileType("rb"), required=True)
    parser.add_argument("--review", type=argparse.FileType("rb"), required=True)
    args = parser.parse_args()
    packet, private = args.packet.read(), args.key.read()
    receipt = json.load(args.receipt)
    if (sha256(packet).hexdigest() != receipt["review_sha256"]
            or sha256(private).hexdigest() != receipt["key_sha256"]):
        parser.error("packet or ranking key SHA-256 mismatch")
    expected = json.loads(packet)
    votes = json.load(args.review)
    if not isinstance(votes.get("reviewer_reference"), str) or not votes["reviewer_reference"].strip():
        parser.error("independent reviewer reference is required")
    if votes.get("packet_sha256") != receipt["review_sha256"]:
        parser.error("review targets a different packet")
    source = json.loads(private)
    if set(votes["cases"]) != {case["id"] for case in expected["cases"]}:
        parser.error("review must cover every case")
    summaries, excluded = {}, {}
    for case in expected["cases"]:
        ident = case["id"]
        vote = votes["cases"][ident]
        grades = vote["grades"]
        if (set(grades) != {item["handle"] for item in case["candidates"]}
                or any(type(grade) is not int or grade not in (0, 1) for grade in grades.values())):
            parser.error(f"{ident} requires a binary decision for every candidate")
        gold = {handle for handle, grade in grades.items() if grade == 1}
        status = vote["status"]
        if status == "unresolved" or (status == "no_evidence" and not gold):
            excluded[ident] = status
            continue
        if status != "answerable" or not gold:
            parser.error(f"{ident} has inconsistent evidence and status")
        for arm, ranked in source[ident]["arms"].items():
            bucket = summaries.setdefault(arm, [])
            bucket.append({str(k): metrics(ranked, gold, k) for k in (1, 3, 10)})
    if not summaries:
        parser.error("no answerable judged cases")
    result = {arm: {str(k): {
        name: mean(item[str(k)][name] for item in rows) for name in ("recall", "mrr", "ndcg")
    } for k in (1, 3, 10)} for arm, rows in summaries.items()}
    print(json.dumps({"split": expected["split"], "reviewer": votes["reviewer_reference"],
                      "cutoff_pool_only": True, "excluded": excluded,
                      "answerable": len(expected["cases"]) - len(excluded), "metrics": result},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
