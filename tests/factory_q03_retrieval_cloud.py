"""New fixed DEV row-level evaluation via the explicit Factory retrieval path.

Only authored fixture documents; no repeated previous delta/full experiment,
no human qrels, no generator, no external inference. Exact row string is gold.
"""
import argparse
import json
from pathlib import Path
import resource
from tempfile import TemporaryDirectory
from time import perf_counter
from statistics import median

from factory_e5_cloud import MODEL, PINS
from factory_q03_cloud import upload, activate
from factory_jobs import FactoryJobs
from factory_validation import verify_encoder_pins
from knowledge_versions import active_dense_index
from knowledge import normalize_persian
from generation_context import select_context
from knowledge_rerank import rerank

# Explicit, fixed, authored DEV test with matching numbers in distractors.
# Gold is the entire named row, not a document-level hit or a bag of numbers.
ROWS = [
    ("آهن", "1538", "7.87"),
    ("مس", "1085", "8.96"),
    ("نقره", "962", "10.49"),
    ("آلومینیوم", "660", "2.70"),
    ("روی", "420", "7.14"),
    ("قلع", "232", "7.31"),
]
# Synthetic filler values have no scientific meaning.
TABLE = "ماده,نقطه ذوب,چگالی\n" + "".join(",".join(row)+"\n" for row in ROWS)
TABLE += "".join(f"نمونه ساختگی {i}, {500+i}, {i}.5\n" for i in range(1, 100))
CASES = [
    ("نقطه ذوب فلز مس چند درجه است؟", "مس", "1085", "8.96"),
    ("چگالی آهن چه مقدار است؟", "آهن", "1538", "7.87"),
    ("در جدول کدام ردیف مقدار 962 را برای نقطه ذوب دارد؟", "نقره", "962", "10.49"),
    ("نقطه ذوب آلومینیوم را پیدا کن.", "آلومینیوم", "660", "2.70"),
    ("چگالی نمونه ساختگی 80 چیست؟", "نمونه ساختگی 80", "580", "80.5"),
    ("ردیف نمونه ساختگی 95 را پیدا کن.", "نمونه ساختگی 95", "595", "95.5"),
]


def row_match(quote, target):
    for line in quote.splitlines():
        cells = [x.strip() for x in line.strip().strip("|").split("|")]
        if tuple(cells) == target:
            return True
    return False


def main(model, receipt):
    verify_encoder_pins(model, MODEL["revision"], PINS)
    start = perf_counter()
    with TemporaryDirectory() as temp:
        root = Path(temp)
        service = FactoryJobs(root/"factory", root/"registry.sqlite3", e5=model)
        try:
            service.create_corpus("materials", "Authored materials")
            docs = upload(service, "materials", {
                "materials.csv": TABLE,
                "distractor.md": "## داده ساختگی\n\nمس و آهن و نقره در نمونه دیگر بررسی شدند. عدد 1085 در این متن فشار آزمایشی است.\n",
                "notes.txt": "نمونه ساختگی 80 و نمونه ساختگی 95 در این یادداشت فقط شناسه آزمایش هستند.\n",
            })
            version, staged, seconds = activate(service, "materials", docs, None)
            assert staged["split_tables"] == 1
            dense = active_dense_index(service.db, "materials")
            ids = {c.id for c in dense.chunks}
            results = {}
            for mode in ("sparse", "dense", "hybrid"):
                rows = []
                for question, *target in CASES:
                    gold = {c.id for c in dense.chunks
                            if c.source == "materials.csv" and row_match(c.quote, tuple(target))}
                    assert len(gold) == 1, {"gold_count":len(gold),"target":target}
                    t = perf_counter()
                    v, hits = service.search_evidence("materials", question, mode, 3)
                    elapsed = perf_counter()-t
                    assert v == version and {c.id for c,_ in hits} <= ids
                    rank = next((i for i,(c,_) in enumerate(hits,1) if c.id in gold), None)
                    rows.append({"rank":rank,"seconds":elapsed})
                results[mode] = {"cases":rows,
                                 "top1":sum(x["rank"]==1 for x in rows),
                                 "recall_at_3":sum(x["rank"] is not None for x in rows),
                                 "mrr_at_3":sum(1/x["rank"] if x["rank"] else 0 for x in rows)/len(rows),
                                 "median_seconds":median(x["seconds"] for x in rows)}
            # Token guard on the real E5 tokenizer. 1023 chars of punctuation
            # produce >512 tokens even though raw request size is allowed.
            bad = "! " * 511
            try:
                service.search_evidence("materials", bad, "dense")
            except ValueError as exc:
                assert str(exc) == "embedding_query_too_long", str(exc)
            else:
                raise AssertionError("query truncation was not blocked")
            # Exercise the actual context algorithm using E5's real tokenizer
            # as a controlled sizing instrument, not a Qwen/Gemini token count.
            q = CASES[0][0]
            _, hits = service.search_evidence("materials", q, "hybrid", 3)
            encoder = service.embedder
            def render(question, chunks):
                return question + "\n" + "\n".join(c.quote for c in chunks)
            def count(prompt):
                return len(encoder.tokenizer(prompt, truncation=False,
                    add_special_tokens=True, verbose=False)["input_ids"])
            context = select_context(q, (c for c,_ in hits), 30, 8, 512,
                                     render=render, count_tokens=count)
            assert context.prompt_tokens + 8 <= 512
            if context.request:
                assert all(c in [x for x,_ in hits] for c in context.request.evidence)
                assert count(render(q, context.request.evidence)) == context.prompt_tokens
            # Rerank adapter contract on the SAME candidates with authored scores,
            # never report this as learned model quality.
            reranked = rerank(q, hits, lambda pairs: range(len(pairs)), len(hits))
            assert {c for c,_ in reranked} == {c for c,_ in hits}
            result = {"scope":"authored row-level DEV, no independent human judgement",
                      "revision":MODEL["revision"], "members":len(dense.chunks),
                      "fixed_queries":len(CASES), "cutoff":3, "retrieval":results,
                      "real_query_overflow_rejected":True,
                      "context_probe":{"tokenizer":"E5 diagnostic, not generator",
                                       "prompt_tokens":context.prompt_tokens,
                                       "reserved":8,"dropped":len(context.dropped_ids)},
                      "rerank":"fixture adapter only; real cross-encoder prior 025, not rerun",
                      "stage_seconds":seconds, "elapsed_seconds":perf_counter()-start,
                      "peak_rss_kib_linux":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}
        finally:
            service.close()
    receipt.parent.mkdir(parents=True, exist_ok=True)
    receipt.write_text(json.dumps(result, indent=2))
    print(json.dumps(result))
    print("PASS: explicit real E5 row-level retrieval, no truncation and context contract")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--target", type=Path, required=True)
    p.add_argument("--receipt", type=Path, required=True)
    args = p.parse_args()
    main(args.target/MODEL["revision"], args.receipt)
