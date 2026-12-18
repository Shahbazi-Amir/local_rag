"""Approved, budgeted Arvan generation from version-bound chat evidence."""

from contextlib import closing
from dataclasses import asdict, dataclass, replace
from hashlib import sha256
import json
import re
import sqlite3
from types import SimpleNamespace

from arvan import ArvanGemini, ArvanSettings, MODEL, post_arvan
from arvan_pilot import (CANARY, LEDGER, ROOT, build_cases, canonical, canary_checkpoint_key,
                         verify_approval)
from generation import Claim, GenerationError, GenerationResult, Usage, VERSION, validate_result_evidence
from generation_context import select_context
from knowledge_ingest import is_ocr_part
from pilot_budget import run_once


def chunk_pin(chunk):
    return sha256(canonical(asdict(chunk))).hexdigest()


FOCUSED_POLICY = "focused-evidence-v3"
_NUMBER_CHARS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩٫٬", "01234567890123456789.,")


def number_tokens(text):
    normalized = text.translate(_NUMBER_CHARS)
    normalized = re.sub(r"(?<=\d)[,،](?=\d{3}(?:\D|$))", "", normalized)
    return set(re.findall(r"(?<![\w.])\d+(?:\.\d+)*(?!\w)", normalized))


def retain_numeric_support(claims):
    """Keep cited number-bearing passages as a limited check, not entailment."""
    retained = []
    for claim in claims:
        needed = number_tokens(claim.text)
        if not needed:
            retained.append(claim)
            continue
        matches = [(chunk, needed & number_tokens(chunk.quote)) for chunk in claim.citations]
        if needed != set().union(*(tokens for _, tokens in matches)):
            continue
        uncovered = needed.copy()
        selected = set()
        for chunk, tokens in sorted(matches, key=lambda match: -len(match[1])):
            if uncovered & tokens:
                selected.add(chunk.id)
                uncovered.difference_update(tokens)
        retained.append(Claim(claim.text, tuple(chunk for chunk, _ in matches if chunk.id in selected)))
    return tuple(retained)


@dataclass(frozen=True)
class ArvanChat:
    adapter: ArvanGemini
    ledger: object
    budget: object
    canary_key: str
    versions: dict
    wire_limit: int

    def prepare(self, question, hits, version):
        approved = self.versions.get(version)
        if approved is None:
            raise GenerationError("active version not approved for external generation")
        evidence = tuple(chunk for chunk, _ in hits)
        if any(approved.get(chunk.id) != chunk_pin(chunk) for chunk in evidence):
            raise GenerationError("evidence differs from approved external snapshot")

        # The approved external request contract predates split tables. Do not
        # silently append headers, remove a row, or spend a dispatch on context
        # that the response boundary would reject. Check ALL pins first.
        from table_context import role
        if any(role(chunk) is not None for chunk in evidence):
            raise GenerationError("split table evidence is not supported by the approved external contract")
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
        return context.request

    def request_key(self, request, version):
        return sha256(canonical({"purpose": "active-chat-v1", "version": version,
                                 "payload": self.adapter.payload(request)})).hexdigest()

    def __call__(self, question, hits, version):
        request = self.prepare(question, hits, version)
        if request is None:
            return GenerationResult("arvan", MODEL, "no_evidence", (), "generative")
        key = self.request_key(request, version)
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
        result = GenerationResult(data["backend"], data["model"], data["status"], claims, "generative",
                                  Usage(**data["usage"]), data["provider_response_id"])
        validate_result_evidence(result, request.evidence)
        if self.adapter.focused:
            claims = retain_numeric_support(claims)
        status = "answered" if claims else "no_evidence"
        return validate_result_evidence(replace(result, status=status, claims=claims), request.evidence)



def verify_existing_chat_ledger(ledger, canary_key):
    """Read-only startup check for an explicitly selected cumulative ledger.

    A real matching completed canary must already exist. Never migrate, create,
    reset, reconcile or reserve here. run_once rechecks the prerequisite,
    pending/overrun and cumulative envelope in its dispatch transaction.
    """
    try:
        path = ledger.resolve(strict=True)
        if not path.is_file():
            raise ValueError("the dedicated Arvan ledger must be an existing file")
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
            row = db.execute("SELECT state, reserved, rated, receipt FROM attempts WHERE key = ?",
                             (canary_key,)).fetchone()
            if (not row or row[0] != "complete" or type(row[1]) is not int or row[1] < 0
                    or type(row[2]) is not int or row[2] < 0 or not row[3]):
                raise ValueError("reviewed canary checkpoint is missing")
            receipt = json.loads(row[3])
            if not isinstance(receipt, dict) or receipt.get("backend") != "arvan" or (
                    receipt.get("model", "").casefold() != MODEL.casefold()
                    or receipt.get("version") != VERSION or not receipt.get("provider_response_id")):
                raise ValueError("reviewed canary receipt is incompatible")
    except (OSError, sqlite3.Error, TypeError, AttributeError) as exc:
        raise ValueError("the existing Arvan ledger is unreadable or incompatible") from exc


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
    response_policy = doc.get("response_policy")
    if response_policy not in (None, FOCUSED_POLICY):
        raise ValueError("unsupported Arvan response policy")
    return ArvanChat(replace(adapter, focused=response_policy == FOCUSED_POLICY),
                     ledger or LEDGER, budget, canary_checkpoint_key(payload_sha, label),
                     doc["approved_versions"], doc["wire_limit"])
