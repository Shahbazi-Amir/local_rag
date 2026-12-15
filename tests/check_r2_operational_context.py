"""Run the local answer entry point with a real budget and saved office evidence."""

import argparse
from contextlib import closing
from dataclasses import replace
import json
from pathlib import Path
import sys
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from light_runtime import BATCH_SIZE, THREADS, run_experiment
from generation_context import select_local_context
from knowledge_snapshot import load_dense_snapshot
from local_rag import answer


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gguf", type=Path, required=True)
    args = parser.parse_args()
    from llama_cpp import Llama

    receipt = json.loads((ROOT / "docs/reports/execution/2026-12-14_022_R1_OFFICE_INDEX.json").read_bytes())
    index = load_dense_snapshot(ROOT / ".m00-runtime/r1-022/dense.zip",
                                receipt["revision"], receipt["artifacts"]["dense.zip"])
    evidence = next(chunk for chunk in index.chunks if chunk.part == "table:1:row:1:column:1")
    oversized = replace(evidence, id="oversized", quote=("متن اضافه " * 400).strip())
    question = "مرمت نسخهٔ خطی چه روزی آغاز می‌شود؟"
    with closing(Llama(model_path=str(args.gguf), n_ctx=256, n_threads=THREADS, n_threads_batch=THREADS,
                                                    n_batch=BATCH_SIZE,
                       n_gpu_layers=0, seed=0, verbose=False)) as llm:
        request = select_local_context(llm, question, [oversized, evidence])
        assert request.request.evidence == (evidence,)
        assert request.dropped_ids == ("oversized",)
        assert answer(llm, question, [(oversized, 1)])["status"] == "no_evidence"
        start = perf_counter()
        result = answer(llm, question, [(oversized, 1), (evidence, 0.9)])
        elapsed = perf_counter() - start
        # The model can abstain; any emitted citation must be from the fitted prompt.
        assert result["status"] in ("answered", "no_evidence")
        if result["status"] == "answered":
            assert result["answer"] == evidence.quote
            assert result["citations"][0]["part"] == evidence.part
            assert result["citations"][0]["chunk_id"] == evidence.id
    print(json.dumps({"exit": 0, "context_limit": 256, "reserved_output": 8,
                      "selected_prompt_tokens": request.prompt_tokens,
                      "selected_ids": [evidence.id], "dropped_ids": request.dropped_ids,
                      "overflow_only_status": "no_evidence", "generation_seconds": elapsed,
                      "result": result}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    raise SystemExit(run_experiment(main))
