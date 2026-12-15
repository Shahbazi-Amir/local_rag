"""Pinned real E5: Factory delta/rebuild/restart and fixed authored DEV queries.

No external article corpus or human judgement is claimed. Product fixtures have
two independent subject domains, mixed Markdown/CSV/TXT, and a long table.
"""
import argparse
from io import BytesIO
import json
from pathlib import Path
import resource
from tempfile import TemporaryDirectory
from time import perf_counter

import numpy as np
from factory_e5_cloud import MODEL, PINS
from factory_jobs import FactoryJobs
from factory_validation import verify_encoder_pins, check_embedding_limits
from knowledge import normalize_persian
from knowledge_dense import build_prepared_index
from knowledge_sparse import build_sparse_index
from knowledge_hybrid import HybridIndex
from knowledge_versions import active_dense_index, move_active, search_active
from dataclasses import replace
from local_rag import normalize

FIXTURES = {
    "physics": {
        "mass.md": "# اندازه‌گیری جرم\n\nجرم نمونه آزمایشگاه ۱۲ کیلوگرم است.\n",
        "light.txt": "طول موج نور سبز ۵۳۲ نانومتر است.\n",
        "obsolete.txt": "حسگر قدیمی فقط در دمای ۹۰ درجه کار می‌کرد.\n",
        "measurements.csv": "شناسه,دما,فشار\n" + "".join(
            f"نمونه آزمایشی {i}, {20+i}, {1000+i}\n" for i in range(1, 100)),
    },
    "biology": {
        "seed.md": "# جوانه‌زنی\n\nبذر گندم در دمای ۲۵ درجه جوانه می‌زند.\n",
        "leaf.txt": "کلروفیل رنگدانه سبز برگ است و نور جذب می‌کند.\n",
        "obsolete.txt": "آزمایش قدیمی ریشه پس از هفت روز متوقف شد.\n",
        "growth.csv": "شناسه,ارتفاع,روز\n" + "".join(
            f"گیاه آزمایشی {i}, {10+i}, {i}\n" for i in range(1, 100)),
    },
}
CHANGES = {
    "physics": ("mass.md", "# اندازه‌گیری جرم\n\nجرم نمونه آزمایشگاه ۱۸ کیلوگرم است.\n",
                "speed.txt", "سرعت صوت در هوا حدود ۳۴۳ متر بر ثانیه است.\n"),
    "biology": ("seed.md", "# جوانه‌زنی\n\nبذر گندم در دمای ۲۷ درجه جوانه می‌زند.\n",
                "water.txt", "آب از طریق آوند چوبی به برگ منتقل می‌شود.\n"),
}
QUERIES = {
    "physics": [("جرم نمونه آزمایشگاه چند کیلوگرم است؟", "mass.md"),
                ("طول موج نور سبز چقدر است؟", "light.txt"),
                ("سرعت صوت در هوا چقدر است؟", "speed.txt")],
    "biology": [("دمای جوانه زنی بذر گندم چیست؟", "seed.md"),
                ("رنگدانه سبز برگ چه نام دارد؟", "leaf.txt"),
                ("آب از طریق کدام آوند به برگ می‌رسد؟", "water.txt")],
}


def wait(service, job, phase, seconds=100):
    service.worker.join(timeout=seconds)
    state = service.get(job["id"])
    assert state["phase"] == phase, {k: state.get(k) for k in ("phase", "step", "error")}
    return state


def upload(service, corpus, items):
    job = service.new_upload(corpus)
    for name, text in items.items():
        raw = text.encode()
        service.upload(job["id"], name, len(raw), BytesIO(raw))
    service.start_conversion(job["id"])
    result = wait(service, job, "converted")
    docs = {}
    for ident in result["documents"]:
        doc, side, _ = service.get_document(ident)
        service.review(ident, doc["revision"], reviewer="CI authored fixture",
                       note="Synthetic test, not product acceptance", approve=True)
        docs[doc["source"]["name"]] = ident
    assert set(docs) == set(items)
    return docs


def activate(service, corpus, docs, expected):
    start = perf_counter()
    job = service.build(corpus, "replace", list(docs.values()), expected)
    staged = wait(service, job, "staged")
    assert next((c.get("active") for c in service.corpora() if c["id"] == corpus), None) == expected
    ident = staged["draft"]["id"]
    service.activation_guard(ident, expected, False)
    move_active(service.db, ident, expected, lambda *_: "CI authored fixture only")
    return ident, staged, perf_counter() - start


def compare(service, corpus, active, staged):
    start = perf_counter()
    dense = active_dense_index(service.db, corpus)
    prepared = [(c, replace(c, quote=normalize_persian(c.quote, "persian.v2").text)) for c in dense.chunks]
    full = build_prepared_index(service.embedder, MODEL["revision"], corpus, prepared,
                                schema="part-membership.v1", normalization="persian.v2")
    full_seconds = perf_counter() - start
    assert dense.manifest == full.manifest
    assert dense.chunks == full.chunks
    np.testing.assert_allclose(dense.vectors, full.vectors, atol=2e-6, rtol=0)
    sparse, full_sparse = build_sparse_index(dense), build_sparse_index(full)
    assert sparse.postings == full_sparse.postings
    assert staged["reused_chunks"] > 0 and staged["inputs_total"] > 0
    assert staged["split_tables"] == 1
    assert not any(c.source == "obsolete.txt" for c in dense.chunks)
    membership = json.loads((service.root / "memberships" / f"{active}.json").read_text())
    for ident, ref in membership.items():
        doc, side, _ = service.get_document(ident)
        name = doc["source"]["name"]
        matching = [c for c in dense.chunks if c.source == name]
        assert matching
        for c in matching:
            block = side["blocks"][c.line - 1]
            offset = (block.get("original_range") or block.get("revision_range") or [0])[0]
            assert c.quote == block["text"][c.start-offset:c.end-offset]
        for n, block in enumerate(side["blocks"], 1):
            if block["type"] != "table":
                continue
            pieces = sorted((c for c in matching if c.line == n), key=lambda c: c.start)
            assert len(pieces) > 1
            assert "".join(c.quote for c in pieces) == block["text"]
            assert pieces[0].part.endswith(":table-header.v1")
            assert all(c.part.endswith(":table-row.v1") for c in pieces[1:])
    check_embedding_limits(service.embedder, ("passage: " + normalize(c.quote) for _, c in prepared))
    metrics = {arm: {"top1": 0, "recall_at_3": 0} for arm in ("dense", "sparse", "hybrid")}
    ranks = {}
    for question, target in QUERIES[corpus]:
        dense_hits = next(dense.search(service.embedder, MODEL["revision"], [question], 3))
        sparse_hits = sparse.search(question, 3)
        v, hybrid_hits = search_active(service.db, corpus, question, 3,
                                       embedder=service.embedder, revision=MODEL["revision"])
        assert v == active
        ref_hits = HybridIndex(full, full_sparse).search(service.embedder, MODEL["revision"],
                                                       question, 3, candidate_k=20)
        assert [c.id for c, _ in hybrid_hits] == [c.id for c, _ in ref_hits]
        for arm, hits in (("dense", dense_hits), ("sparse", sparse_hits), ("hybrid", hybrid_hits)):
            sources = [c.source for c, _ in hits]
            metrics[arm]["top1"] += int(bool(sources) and sources[0] == target)
            metrics[arm]["recall_at_3"] += int(target in sources)
        ranks[question] = [c.id for c, _ in hybrid_hits]
    return {"members": len(dense.chunks), "reused_chunks": staged["reused_chunks"],
            "fresh_inputs": staged["inputs_total"], "split_tables": staged["split_tables"],
            "max_abs_vector_error": float(np.max(np.abs(dense.vectors-full.vectors))),
            "full_reencode_seconds": full_seconds, "fixed_dev_questions": len(QUERIES[corpus]),
            "metrics_source_level_counts": metrics,
            "chunk_ids": [c.id for c in dense.chunks], "ranks": ranks}


def run(model, receipt):
    verify_encoder_pins(model, MODEL["revision"], PINS)
    start = perf_counter()
    result = {"scope": "two authored mixed-format DEV fixtures, no human relevance judgement",
              "revision": MODEL["revision"], "corpora": {}}
    with TemporaryDirectory() as temp:
        root = Path(temp)
        service = FactoryJobs(root / "factory", root / "registry.sqlite3", e5=model)
        try:
            for corpus, items in FIXTURES.items():
                service.create_corpus(corpus, corpus)
                docs = upload(service, corpus, items)
                old, initial, initial_seconds = activate(service, corpus, docs, None)
                change, text, added, added_text = CHANGES[corpus]
                docs.update(upload(service, corpus, {change: text, added: added_text}))
                del docs["obsolete.txt"]
                active, staged, delta_seconds = activate(service, corpus, docs, old)
                data = compare(service, corpus, active, staged)
                data.update(initial_stage_seconds=initial_seconds, delta_stage_seconds=delta_seconds)
                result["corpora"][corpus] = data
            a, b = result["corpora"].values()
            assert not set(a["chunk_ids"]) & set(b["chunk_ids"])
            service.close()
            # New Factory object and database reads, same model kept in process only
            # for query equivalence; no cached DenseIndex.
            service = FactoryJobs(root / "factory", root / "registry.sqlite3", e5=model)
            model_instance = service._load_e5()
            for corpus, data in result["corpora"].items():
                dense = active_dense_index(service.db, corpus)
                assert [c.id for c in dense.chunks] == data["chunk_ids"]
                for question, expected in data.pop("ranks").items():
                    _, hits = search_active(service.db, corpus, question, 3, embedder=model_instance,
                                            revision=MODEL["revision"])
                    assert [c.id for c, _ in hits] == expected
                del data["chunk_ids"]
                data["restart_rankings_equal"] = True
        finally:
            service.close()
    result.update(elapsed_seconds=perf_counter()-start,
                  peak_rss_kib_linux=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    receipt.parent.mkdir(parents=True, exist_ok=True)
    receipt.write_text(json.dumps(result, indent=2))
    print(json.dumps(result))
    print("PASS: real E5 mixed-format Factory delta/rebuild, row spans, two corpora, reload")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--target", type=Path, required=True)
    p.add_argument("--receipt", type=Path, required=True)
    args = p.parse_args()
    run(args.target / MODEL["revision"], args.receipt)
