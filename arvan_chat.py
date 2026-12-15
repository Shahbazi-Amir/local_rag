"""Approved, budgeted Arvan generation from version-bound chat evidence."""

from dataclasses import asdict, dataclass
from hashlib import sha256
import json
from types import SimpleNamespace

from arvan import ArvanGemini, ArvanSettings, MODEL, post_arvan
from arvan_pilot import (CANARY, LEDGER, ROOT, build_cases, canonical, canary_checkpoint_key,
                         verify_approval)
from generation import Claim, GenerationError, GenerationResult, Usage, VERSION
from generation_context import select_context
from knowledge_ingest import is_ocr_part
from pilot_budget import run_once


def chunk_pin(chunk):
    return sha256(canonical(asdict(chunk))).hexdigest()


@dataclass(frozen=True)
class ArvanChat:
    adapter: ArvanGemini
    ledger: object
    budget: object
    canary_key: str
    versions: dict
    wire_limit: int

    def __call__(self, question, hits, version):
        approved = self.versions.get(version)
        if approved is None:
            raise GenerationError("active version not approved for external generation")
        evidence = tuple(chunk for chunk, _ in hits)
        if any(approved.get(chunk.id) != chunk_pin(chunk) for chunk in evidence):
            raise GenerationError("evidence differs from approved external snapshot")

        evidence = tuple(chunk for chunk in evidence if not is_ocr_part(chunk.part))

        def render(prompt, chunks):
            request = SimpleNamespace(question=prompt, evidence=chunks, max_output_tokens=512)
            return json.dumps(self.adapter.payload(request))

        # Fit actual serialized bytes. The separately approved provider token bound
        # and reported usage are enforced by the existing ledger.
        context = select_context(
            question, evidence, 30, 512, self.wire_limit + 512,
            render=render, count_tokens=lambda payload: len(payload.encode()),
        )
        request = context.request
        if request is None:
            return GenerationResult("arvan", MODEL, "no_evidence", (), "generative")
        payload = self.adapter.payload(request)
        key = sha256(canonical({"purpose": "active-chat-v1", "version": version,
                               "payload": payload})).hexdigest()
        data = run_once(self.ledger, key, self.budget,
                        lambda: self.adapter.generate(request), self.canary_key)
        originals = {chunk.id: chunk for chunk in request.evidence}
        if data.get("version") != VERSION or data.get("model", "").casefold() != MODEL.casefold():
            raise GenerationError("cached response contract mismatch")
        try:
            claims = tuple(Claim(row["text"], tuple(originals[c["id"]] for c in row["citations"]))
                           for row in data["claims"])
        except (KeyError, TypeError) as exc:
            raise GenerationError("cached citation not in approved evidence") from exc
        return GenerationResult(data["backend"], data["model"], data["status"], claims, "generative",
                                Usage(**data["usage"]), data["provider_response_id"])


def load_arvan_chat(path, expected_sha, *, ledger=None):
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != expected_sha:
        raise ValueError("Arvan chat policy SHA-256 mismatch")
    doc = json.loads(raw)
    if doc.get("schema") != "arvan-chat-policy.v1":
        raise ValueError("unsupported Arvan chat policy")
    adapter = ArvanGemini(ArvanSettings.from_dotenv(ROOT / ".env"), post_arvan)
    manifest, cases = build_cases(adapter)
    approval = doc["canary_approval"]
    budget = verify_approval(approval, manifest, cases, "batch")
    label = approval.get("canary_attempt")
    if not label:
        raise ValueError("Arvan chat requires a reviewed independent canary")
    payload_sha = next(row["payload_sha256"] for row, _ in cases if row["id"] == CANARY)
    if (type(doc["wire_limit"]) is not int or not 1 <= doc["wire_limit"] <= budget.input_limit
            or budget.output_limit < 512 or not doc["approved_versions"]):
        raise ValueError("invalid Arvan context policy")
    if ledger is not None:
        ledger = ledger.resolve(strict=True)
        if not ledger.is_file():
            raise ValueError("the dedicated Arvan ledger must be an existing file")
    return ArvanChat(adapter, ledger or LEDGER, budget, canary_checkpoint_key(payload_sha, label),
                     doc["approved_versions"], doc["wire_limit"])
