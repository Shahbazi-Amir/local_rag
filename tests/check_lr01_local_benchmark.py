"""Measure local extractive generation on frozen diagnostic retrieval candidates."""
import argparse
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import resource
import socket
import sys
from time import perf_counter_ns

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from light_runtime import BATCH_SIZE, THREADS, run_experiment
from generation_context import select_local_context
from knowledge_snapshot import load_dense_snapshot
from local_rag import evidence_grammar, render_evidence_prompt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gguf", type=Path, required=True)
    args = parser.parse_args()
    import numpy as np
    from llama_cpp import Llama

    try:
        socket.socket()
    except PermissionError:
        network_blocked = True
    else:
        with socket.socket() as test:
            try:
                test.connect(("127.0.0.1", 9))
            except PermissionError:
                network_blocked = True
            except OSError:
                network_blocked = False
            else:
                network_blocked = False
    if not network_blocked:
        raise RuntimeError("require the OS deny-network profile")
    report = ROOT / "docs/reports/execution/2026-12-14_017_R1_PROJECT_DEV.json"
    raw = report.read_bytes()
    receipt = json.loads(raw)
    qrels = json.loads((ROOT / "tests/r1_project_docs_dev.json").read_bytes())["corpora"]
    rows = []
    with closing(Llama(model_path=str(args.gguf), n_ctx=512, n_threads=THREADS, n_threads_batch=THREADS,
                                                    n_batch=BATCH_SIZE,
                       n_gpu_layers=0, seed=0, verbose=False)) as llm:
        for corpus, selected_ids in (("project-architecture", {"A01", "A03", "A07"}),
                                     ("project-execution", {"B04", "B07"})):
            data = receipt["corpora"][corpus]
            dense = load_dense_snapshot(ROOT / ".m00-runtime/r1-017" / corpus / "dense.zip",
                                        receipt["revision"], data["artifacts"]["dense.zip"])
            chunks = {c.id: c for c in dense.chunks}
            prompts = {q["id"]: q["question"] for q in qrels[corpus]}
            for row in data["evaluation"]["cases"]:
                if row["id"] not in selected_ids:
                    continue
                q = prompts[row["id"]]
                candidates = [chunks[hit["id"]] for hit in row["arms"]["hybrid"]["hits"][:5]]
                fit = select_local_context(llm, q, candidates)
                assert fit.request is not None
                evidence = fit.request.evidence
                prompt = render_evidence_prompt(q, [(chunk, 0) for chunk in evidence])
                labels, grammar = evidence_grammar(len(evidence))
                first = None
                fragments = []
                started = perf_counter_ns()
                for event in llm(prompt, max_tokens=8, temperature=0, grammar=grammar, stream=True):
                    fragment = event["choices"][0]["text"]
                    if fragment:
                        if first is None:
                            first = perf_counter_ns()
                        fragments.append(fragment)
                stopped = perf_counter_ns()
                label = "".join(fragments).strip()
                assert label in labels and first is not None
                chosen = evidence[int(label) - 1].id if label != "NONE" else None
                gold = set(row["gold"])
                elapsed = (stopped - started) / 1e9
                emitted = len(llm.tokenize(label.encode(), add_bos=False))
                rows.append({"case": row["id"], "elapsed_seconds": elapsed,
                             "ttft_seconds": (first - started) / 1e9, "prompt_tokens": fit.prompt_tokens,
                             "output_tokens_retokenized": emitted,
                             "output_tokens_per_second_including_prefill": emitted / elapsed,
                             "expected_evidence": bool(gold), "gold_in_context": len(gold & {c.id for c in evidence}),
                             "selected": chosen, "selection_matches_qrels": chosen in gold if gold else chosen is None})
    print(json.dumps({"exit": 0, "offline_profile_verified": network_blocked,
                      "candidate_receipt_sha256": sha256(raw).hexdigest(),
                      "mode": "extractive-single-citation", "cases": rows,
                      "p50_seconds": float(np.percentile([r["elapsed_seconds"] for r in rows], 50)),
                      "p95_seconds": float(np.percentile([r["elapsed_seconds"] for r in rows], 95)),
                      "peak_rss_bytes_macos": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss},
                     indent=2))


if __name__ == "__main__":
    raise SystemExit(run_experiment(main))
