"""Compare local free generation with three completed Gemini browser requests."""

import argparse
from contextlib import closing
from hashlib import file_digest, sha256
import json
from pathlib import Path
import sqlite3
import sys
from time import perf_counter
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from arvan import ArvanGemini, ArvanSettings, MODEL
from arvan_chat import ArvanChat
from arvan_pilot import canonical
from check_r4_registry_browser import ARVAN_BROWSER_CASES
from knowledge_versions import search_active
from light_runtime import BATCH_SIZE, THREADS, run_experiment

MODEL_SHA = "f521a15453fd7f820e8467f4a307c99e44f5ab9cc24273d2fe67cd7cb1288f05"


class CapturePayload(ArvanGemini):
    def payload(self, req):
        self.request = req
        return super().payload(req)


def local_answer(llm, request):
    evidence = "\n".join(f"[{i}] {chunk.quote}" for i, chunk in enumerate(request.evidence, 1))
    prompt = ("<|im_start|>system\n"
              "فقط با استفاده از شواهد پاسخ کوتاه فارسی بده و شمارهٔ شاهد را در کروشه بنویس. "
              "اگر شواهد کافی نیست، فقط بگو «شاهد کافی نیست».<|im_end|>\n"
              f"<|im_start|>user\nشواهد:\n{evidence}\nپرسش: {request.question}"
              "<|im_end|>\n<|im_start|>assistant\n")
    llm.reset()
    started = perf_counter()
    first, parts, finish = None, [], None
    for chunk in llm(prompt, max_tokens=96, stream=True, temperature=0):
        item = chunk["choices"][0]
        if item["text"]:
            if first is None:
                first = perf_counter()
            parts.append(item["text"])
        if item["finish_reason"]:
            finish = item["finish_reason"]
    elapsed = perf_counter() - started
    answer = "".join(parts).strip()
    tokens = len(llm.tokenize("".join(parts).encode(), add_bos=False))
    return {"answer": answer, "finish_reason": finish, "seconds": elapsed,
            "first_text_seconds": first - started if first is not None else None,
            "retokenized_output_count": tokens}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("gguf", "db", "policy", "ledger"):
        parser.add_argument(f"--{arg}", type=Path, required=True)
    parser.add_argument("--policy-sha", required=True)
    args = parser.parse_args()
    with args.gguf.open("rb") as stream:
        if file_digest(stream, "sha256").hexdigest() != MODEL_SHA:
            parser.error("only the audited Qwen GGUF is accepted")
    raw_policy = args.policy.read_bytes()
    if sha256(raw_policy).hexdigest() != args.policy_sha:
        parser.error("unexpected policy SHA")
    policy = json.loads(raw_policy)
    historical = json.loads((ROOT / "docs/reports/execution/2026-12-15_060_BROWSER_ARVAN.json").read_bytes())
    adapter = CapturePayload(ArvanSettings(MODEL, "offline-diagnostic"), None)
    arvan = ArvanChat(adapter, args.ledger, None, "no-dispatch", policy["approved_versions"],
                      policy["wire_limit"])

    def read_only_receipt(path, key, _budget, _dispatch, _prerequisite):
        with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
            row = db.execute("SELECT receipt FROM attempts WHERE key=? AND state='complete'",
                             (key,)).fetchone()
        if row is None:
            raise ValueError("a completed receipt for the exact payload is required")
        return json.loads(row[0])

    cases = []
    with patch("arvan_chat.run_once", read_only_receipt):
        for (case, question), previous in zip(ARVAN_BROWSER_CASES, historical["cases"], strict=True):
            version, hits = search_active(args.db, "synthetic-dev", question)
            assert case == previous["case"] and version == historical["version_id"]
            gemini = arvan(question, hits, version)
            request = adapter.request
            assert gemini.status == previous["status"]
            assert [claim.text for claim in gemini.claims] == [claim["text"] for claim in previous["claims"]]
            evidence = [{"label": i, "chunk_id": chunk.id, "source": chunk.source, "line": chunk.line}
                        for i, chunk in enumerate(request.evidence, 1)]
            cases.append((request, {"case": case, "evidence": evidence,
                                    "gemini_payload_sha256": sha256(canonical(adapter.payload(request))).hexdigest(),
                                    "gemini": previous}))

    from llama_cpp import Llama

    started = perf_counter()
    llm = Llama(model_path=str(args.gguf.resolve()), n_ctx=1024, n_threads=THREADS,
                n_threads_batch=THREADS, n_batch=BATCH_SIZE, n_gpu_layers=0, seed=0, verbose=False)
    with closing(llm):
        load_seconds = perf_counter() - started
        for request, row in cases:
            row["qwen"] = local_answer(llm, request)
    print(json.dumps({"exit": 0, "version_id": historical["version_id"], "policy_sha256": args.policy_sha,
                      "gguf_sha256": MODEL_SHA, "load_seconds": load_seconds, "new_dispatches": 0,
                      "cases": [row for _, row in cases]}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    raise SystemExit(run_experiment(main))
