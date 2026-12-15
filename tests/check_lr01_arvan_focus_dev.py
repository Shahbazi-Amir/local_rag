"""Check only the two known defects on the same public DEV questions and evidence."""

import argparse
from dataclasses import asdict
from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from arvan_chat import FOCUSED_POLICY, load_arvan_chat, number_tokens
from arvan_pilot import canonical, LEDGER
from check_lr01_arvan_public_dev import PUBLIC_CASES, PUBLIC_CORPUS, read_only_receipt
from knowledge_versions import search_active
from pilot_budget import checkpoint_totals

LEGACY_POLICY_SHA = "af97113eeeb0fe6fcea5627d2cbd269b3160323bcf582731b73418c732f032fe"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixture", type=Path, default=ROOT / ".m00-runtime/arvan-public-073")
    parser.add_argument("--policy", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--live", action="store_true", help="dispatch only after local preflight")
    args = parser.parse_args()
    root = args.fixture
    legacy_raw = (root / "chat-policy.json").read_bytes()
    if sha256(legacy_raw).hexdigest() != LEGACY_POLICY_SHA:
        parser.error("original policy pin mismatch")
    policy = dict(json.loads(legacy_raw), response_policy=FOCUSED_POLICY)
    raw = canonical(policy) + b"\n"
    if args.policy.exists():
        if args.policy.read_bytes() != raw:
            parser.error("focused policy differs from the original approved evidence")
    else:
        with args.policy.open("xb") as stream:
            stream.write(raw)
    policy_sha = sha256(raw).hexdigest()
    old = load_arvan_chat(root / "chat-policy.json", LEGACY_POLICY_SHA, ledger=LEDGER)
    new = load_arvan_chat(args.policy, policy_sha, ledger=LEDGER)
    previous = json.loads((ROOT / "docs/reports/execution/2026-12-15_073_ARVAN.json").read_bytes())
    planned = []
    for (name, question), earlier in zip(PUBLIC_CASES[:2], previous["cases"][:2], strict=True):
        version, hits = search_active(root / "registry.sqlite3", PUBLIC_CORPUS, question)
        baseline, updated = (chat.prepare(question, hits, version) for chat in (old, new))
        if (version != previous["version_id"] or name != earlier["case"] or baseline is None or updated is None
                or [x.id for x in updated.evidence] != earlier["witness_ids_sent"]
                or updated.evidence != baseline.evidence):
            raise ValueError("scope of the original DEV case changed")
        old_key, new_key = old.request_key(baseline, version), new.request_key(updated, version)
        if old_key == new_key:
            raise ValueError("the payload did not change; no new dispatch is allowed")
        read_only_receipt(LEDGER, old_key, None, None, None)
        planned.append((name, question, version, hits, new_key))
    before = checkpoint_totals(LEDGER)
    initial = {"policy_sha256": policy_sha, "same_questions_and_evidence": True,
               "cases_planned": [item[0] for item in planned], "before": before,
               "reservation_rial_per_request": new.budget.reservation / 1_000_000}
    if not args.live:
        args.out.write_text(json.dumps(initial, indent=2) + "\n")
        print(json.dumps(initial, indent=2))
        return
    with args.out.open("x", encoding="utf-8") as output:
        def record(row):
            output.write(json.dumps(row, ensure_ascii=False) + "\n")
            output.flush()

        record(initial)
        for name, question, version, hits, key in planned:
            result = new(question, hits, version)
            billed = read_only_receipt(LEDGER, key, None, None, None)
            claims = [{"text": claim.text, "citations": [{"source": chunk.source, "line": chunk.line}
                                                          for chunk in claim.citations]} for claim in result.claims]
            reported = set().union(*(number_tokens(claim.text) for claim in result.claims))
            expected = {"6.0.1"} if name == "instruction" else {"6.0.1", "9.938", "10.842"}
            correct = result.status == "answered" and expected <= reported and "7.0.0" not in reported
            record({"case": name, "status": result.status, "expected_numbers_preserved": correct,
                    "claims": claims, "provider_citation_count": sum(len(x["citations"]) for x in billed["claims"]),
                    "usage": asdict(result.usage), "latency_seconds": billed["latency_seconds"],
                    "rated_cost_rial": billed["rated_cost_rial"],
                    "budget_debit_rial": billed["provisional_budget_debit_rial"]})
            if name == "instruction" and not correct:
                break
        record({"after": checkpoint_totals(LEDGER)})


if __name__ == "__main__":
    main()
