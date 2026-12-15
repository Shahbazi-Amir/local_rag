"""Build the Arvan preflight locally, or run the explicitly approved DEV pilot."""

import argparse
from dataclasses import asdict
from hashlib import sha256
import json
from pathlib import Path
import re
from time import monotonic

from arvan import ArvanGemini, ArvanSettings, ENDPOINT, MODEL, post_arvan
from generation import GenerationError, GenerationRequest, VERSION
from local_rag import load_chunks
from pilot_budget import Budget, checkpoint_totals, run_once


ROOT = Path(__file__).resolve().parent
DEV = ROOT / "docs/reports/execution/2026-12-14_003_API_PREFLIGHT.json"
RUNTIME = ROOT / ".m00-runtime"
LEDGER = RUNTIME / "arvan-dev-checkpoints.sqlite3"
CANARY = "DEV-01"
SILENT_CEILING_IRR = 999_999
PROJECT_CEILING_IRR = 4_999_999


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def build_cases(adapter):
    source = json.loads(DEV.read_bytes())
    files = sorted((ROOT / "fixtures/m00").glob("*.txt"))
    if {p.name: sha256(p.read_bytes()).hexdigest() for p in files} != source["fixtures"]:
        raise GenerationError("DEV fixture hashes differ from the approved source")
    evidence = tuple(load_chunks(files))
    cases = []
    for case in source["cases"]:
        req = GenerationRequest(case["question"], evidence, source["timeout_seconds"],
                                source["max_output_tokens"])
        payload = canonical(adapter.payload(req))
        row = {name: case[name] for name in (
            "id", "question", "expected_answer", "expected_locators",
        )}
        row.update(payload_sha256=sha256(payload).hexdigest(),
                   serialized_payload_bytes=len(payload))
        cases.append((row, req))
    manifest = {
        "version": VERSION,
        "endpoint": ENDPOINT,
        "model": MODEL,
        "fixtures": source["fixtures"],
        "canary": CANARY,
        "timeout_seconds": source["timeout_seconds"],
        "max_output_tokens": source["max_output_tokens"],
        "cases": [row for row, _ in cases],
    }
    return manifest, cases


def canary_checkpoint_key(payload_sha, label=None):
    if label is None:
        return payload_sha
    if not isinstance(label, str) or not re.fullmatch(r"[A-Za-z0-9._-]{1,64}", label):
        raise GenerationError("invalid canary attempt label")
    return sha256(canonical({"payload_sha256": payload_sha, "attempt": label})).hexdigest()


def verify_approval(approval, manifest, cases, phase):
    digest = sha256(canonical(manifest)).hexdigest()
    if approval.get("manifest_sha256") != digest or approval.get("phase") != phase:
        raise GenerationError("approval does not cover this manifest and phase")
    if approval.get("billing_unit") != "IRR" or not all(
        isinstance(approval.get(field), str) and approval[field].strip()
        for field in ("tariff_evidence", "token_bound_evidence", "owner_approval_reference")
    ):
        raise GenerationError("approval requires tariff, token bound, and owner evidence")
    if phase == "batch" and not approval.get("reviewed_canary_reference"):
        raise GenerationError("batch requires canary review evidence")
    budget = Budget(**approval["budget"])
    if budget.approved_total_rial > PROJECT_CEILING_IRR:
        raise GenerationError("budget at or above 500,000 toman requires owner authorization")
    if budget.approved_total_rial > SILENT_CEILING_IRR and not (
        isinstance(approval.get("owner_notice_reference"), str)
        and approval["owner_notice_reference"].strip()
    ):
        raise GenerationError("notify owner before entering the 100,000–500,000 toman tier")
    canary_checkpoint_key("validation", approval.get("canary_attempt"))
    # The proof of the provider token bound must come from preflight. Wire bytes
    # are an extra conservative size limit, not a provider token count.
    if any(row["serialized_payload_bytes"] > budget.input_limit or
           req.max_output_tokens > budget.output_limit for row, req in cases):
        raise GenerationError("prepared payload exceeds the approved envelope")
    return budget


def execute(approval_path, phase):
    approval = json.loads(approval_path.read_bytes())
    settings = ArvanSettings.from_dotenv(ROOT / ".env")
    adapter = ArvanGemini(settings, post_arvan)
    manifest, cases = build_cases(adapter)
    budget = verify_approval(approval, manifest, cases, phase)
    RUNTIME.mkdir(mode=0o700, exist_ok=True)
    canary = canary_checkpoint_key(
        next(row["payload_sha256"] for row, _ in cases if row["id"] == CANARY),
        approval.get("canary_attempt"))
    for row, req in cases:
        is_canary = row["id"] == CANARY
        if is_canary != (phase == "canary"):
            continue
        start = monotonic()
        result = run_once(LEDGER, canary if is_canary else row["payload_sha256"], budget,
                          lambda: adapter.generate(req), None if is_canary else canary)
        print(json.dumps({"case": row["id"], "elapsed_seconds": monotonic() - start,
                          "receipt": result}, ensure_ascii=False), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--status", action="store_true", help="read only local budget state")
    parser.add_argument("--approval", type=Path)
    parser.add_argument("--phase", choices=("canary", "batch"))
    args = parser.parse_args()
    if args.status:
        if args.approval is not None or args.phase is not None:
            parser.error("--status cannot be combined with dispatch options")
        print(json.dumps(checkpoint_totals(LEDGER), indent=2))
    elif args.approval is None and args.phase is None:
        # No auth file is consulted in preflight mode.
        manifest, _ = build_cases(ArvanGemini(ArvanSettings(MODEL, "offline-only"), None))
        print(json.dumps({"manifest_sha256": sha256(canonical(manifest)).hexdigest(),
                          "manifest": manifest}, ensure_ascii=False, indent=2))
    elif args.approval is None or args.phase is None:
        parser.error("an approved dispatch requires both --approval and --phase")
    else:
        execute(args.approval, args.phase)


if __name__ == "__main__":
    main()
