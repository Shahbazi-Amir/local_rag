"""Test context fitting with the actual Qwen GGUF vocabulary and saved R1 hits."""

import argparse
from contextlib import closing
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from light_runtime import THREADS, run_experiment
from generation_context import select_context
from knowledge_snapshot import load_dense_snapshot
from local_rag import render_evidence_prompt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gguf", type=Path, required=True)
    args = parser.parse_args()
    from llama_cpp import Llama

    report = json.loads((ROOT / "docs/reports/execution/2026-12-14_017_R1_PROJECT_DEV.json").read_bytes())
    corpus = report["corpora"]["project-architecture"]
    dense = load_dense_snapshot(ROOT / ".m00-runtime/r1-017/project-architecture/dense.zip",
                                report["revision"], corpus["artifacts"]["dense.zip"])
    identifier = {chunk.id: chunk for chunk in dense.chunks}
    hits = corpus["evaluation"]["cases"][0]["arms"]["hybrid"]["hits"]
    ranked = [identifier[hit["id"]] for hit in hits]
    question = "وقتی مدرک کافی برای سؤال پیدا نشود، خروجی مورد انتظار چیست؟"

    def render(query, evidence):
        return render_evidence_prompt(query, [(chunk, 0) for chunk in evidence])

    with closing(Llama(model_path=str(args.gguf), vocab_only=True, n_threads=THREADS, verbose=False)) as llm:
        def count(prompt):
            return len(llm.tokenize(prompt.encode(), special=True))

        empty = count(render(question, ()))
        first = count(render(question, ranked[:1]))
        all_tokens = count(render(question, ranked))
        chosen = select_context(question, [ranked[0], *ranked], 15, 8, first + 8,
                                render=render, count_tokens=count)
        assert chosen.request is not None
        assert chosen.request.evidence[0] == ranked[0]
        assert len({chunk.id for chunk in chosen.request.evidence}) == len(chosen.request.evidence)
        assert chosen.prompt_tokens == count(render(question, chosen.request.evidence))
        assert chosen.prompt_tokens + 8 <= first + 8 and chosen.dropped_ids
        no_fit = select_context(question, ranked, 15, 8, empty + 8,
                                render=render, count_tokens=count)
        assert no_fit.request is None and len(no_fit.dropped_ids) == len(ranked)
        try:
            select_context(question, ranked, 15, 8, empty + 7, render=render, count_tokens=count)
        except ValueError:
            pass
        else:
            raise AssertionError("excessive prompt accepted")
    print(json.dumps({"exit": 0, "backend": "Qwen GGUF vocab_only",
                      "candidate_count": len(ranked), "unbounded_prompt_tokens": all_tokens,
                      "empty_prompt_tokens": empty, "context_limit": first + 8,
                      "reserved_output": 8, "selected_prompt_tokens": chosen.prompt_tokens,
                      "selected_ids": [c.id for c in chosen.request.evidence],
                      "dropped_ids": chosen.dropped_ids, "no_fit_abstains": True,
                      "question_overflow_rejected": True}, indent=2))


if __name__ == "__main__":
    raise SystemExit(run_experiment(main))
