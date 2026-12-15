"""One explicitly pinned public-fixture pilot from active retrieval to Arvan."""

import argparse
from hashlib import sha256
import json
from pathlib import Path

from arvan import ArvanGemini, ArvanSettings, MODEL, post_arvan
from arvan_pilot import (CANARY, LEDGER, ROOT, build_cases, canonical, canary_checkpoint_key,
                         verify_approval)
from generation import GenerationRequest
from knowledge_versions import search_active
from pilot_budget import run_once


QUESTION = "باغ نارون و کتابخانهٔ سرو هر کدام چه ساعتی باز می‌شوند؟"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, required=True)
    parser.add_argument("--approval", type=Path)
    args = parser.parse_args()
    settings = ArvanSettings.from_dotenv(ROOT / ".env") if args.approval else ArvanSettings(MODEL, "dry")
    adapter = ArvanGemini(settings, post_arvan)
    approved, cases = build_cases(adapter)
    version, hits = search_active(args.db, "synthetic-dev", QUESTION, 4)
    if not hits:
        raise ValueError("fixture retrieval has no evidence")
    evidence = tuple(chunk for chunk, _ in hits)
    for chunk in evidence:
        if chunk.source not in approved["fixtures"]:
            raise ValueError("external pilot only permits public pinned fixture files")
        raw = (ROOT / "fixtures/m00" / chunk.source).read_bytes()
        if sha256(raw).hexdigest() != chunk.sha256 or chunk.sha256 != approved["fixtures"][chunk.source]:
            raise ValueError("evidence source SHA-256 mismatch")
        if raw.decode()[chunk.start:chunk.end] != chunk.quote:
            raise ValueError("evidence does not match public fixture window")
    req = GenerationRequest(QUESTION, evidence, approved["timeout_seconds"], approved["max_output_tokens"])
    payload = canonical(adapter.payload(req))
    digest = sha256(payload).hexdigest()
    manifest = {"purpose": "active-synthetic-dev", "version_id": version, "payload_sha256": digest,
                "serialized_payload_bytes": len(payload), "evidence_ids": [c.id for c in evidence]}
    if args.approval is None:
        print(json.dumps({"manifest": manifest,
                          "manifest_sha256": sha256(canonical(manifest)).hexdigest()}, indent=2))
        return
    approval = json.loads(args.approval.read_bytes())
    label = approval.get("canary_attempt")
    if not label:
        raise ValueError("integration requires an independent reviewed canary")
    budget = verify_approval(approval, manifest, [(manifest, req)], "batch")
    canary = next(row["payload_sha256"] for row, _ in cases if row["id"] == CANARY)
    key = sha256(canonical(manifest)).hexdigest()
    result = run_once(LEDGER, key, budget, lambda: adapter.generate(req), canary_checkpoint_key(canary, label))
    print(json.dumps({"version_id": version, "payload_sha256": digest, "receipt": result},
                     ensure_ascii=False))


if __name__ == "__main__":
    main()
