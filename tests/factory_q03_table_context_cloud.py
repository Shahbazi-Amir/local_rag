"""Controlled prior row-group versus individual-row DEV, real E5 and pinned GGUF.

Same authored DEV cases as previous report, not a held-out test.
Only the fixed public model weights are fetched. No external generation.
"""
import argparse
from contextlib import closing
from dataclasses import replace
from hashlib import file_digest, sha256
import json
from pathlib import Path
import resource
from tempfile import TemporaryDirectory
from time import perf_counter

from factory_e5_cloud import MODEL, PINS
from factory_q03_cloud import upload, activate
from factory_q03_retrieval_cloud import TABLE, CASES, row_match
from factory_jobs import FactoryJobs
from factory_validation import verify_encoder_pins, table_passage_spans
from generation_context import select_context, select_local_context
from knowledge import normalize_persian
from knowledge_dense import build_prepared_index
from knowledge_hybrid import HybridIndex
from knowledge_sparse import build_sparse_index
from knowledge_versions import active_dense_index, search_active
from local_rag import render_evidence_prompt
from table_context import HEADER, ROW, role, header_map, linked_header

ROOT = Path(__file__).resolve().parents[1]
QWEN = json.loads((ROOT/"packaging/model-manifest.json").read_text())["models"]["qwen"]
REPO = "Qwen/Qwen2-1.5B-Instruct-GGUF"
REVISION = "d084dedd60884cec9c960aa48c95701366b0d71a"


def download(target):
    from huggingface_hub import HfApi, hf_hub_download
    info = HfApi().model_info(REPO, revision=REVISION, files_metadata=True, token=False)
    assert info.sha == REVISION and info.card_data.license == "apache-2.0"
    item, = (x for x in info.siblings if x.rfilename == QWEN["filename"])
    assert item.lfs.sha256 == QWEN["sha256"] and 0 < item.size < 1050*1024**2
    path = Path(hf_hub_download(REPO, QWEN["filename"], revision=REVISION,
                                local_dir=target, token=False))
    with path.open("rb") as stream:
        assert file_digest(stream, "sha256").hexdigest() == QWEN["sha256"]
    print(json.dumps({"qwen_sha256":QWEN["sha256"],"qwen_revision":REVISION,"bytes":item.size}))


def run(target, qwen, receipt):
    from llama_cpp import Llama
    from llama_cpp import __version__ as llama_version
    model = target/MODEL["revision"]
    verify_encoder_pins(model, MODEL["revision"], PINS)
    path = qwen/QWEN["filename"]
    with path.open("rb") as stream:
        assert file_digest(stream, "sha256").hexdigest() == QWEN["sha256"]
    start = perf_counter()
    with TemporaryDirectory() as temp:
        root = Path(temp)
        service = FactoryJobs(root/"factory", root/"registry.sqlite3", e5=model)
        try:
            service.create_corpus("materials","Authored materials")
            docs = upload(service,"materials",{
                "materials.csv": TABLE,
                "distractor.md": "## داده ساختگی\n\nمس و آهن و نقره در نمونه دیگر بررسی شدند. عدد 1085 در این متن فشار آزمایشی است.\n",
                "notes.txt": "نمونه ساختگی 80 و نمونه ساختگی 95 در این یادداشت فقط شناسه آزمایش هستند.\n",
            })
            version, staged, stage_seconds = activate(service,"materials",docs,None)
            dense = active_dense_index(service.db,"materials")
            header, = (c for c in dense.chunks if role(c)==HEADER)
            rows = sorted((c for c in dense.chunks if role(c)==ROW),key=lambda c:c.start)
            assert len(rows)==105 and staged["split_tables"]==1
            doc, side, _ = service.get_document(docs["materials.csv"])
            table, = (b for b in side["blocks"] if b["type"]=="table")
            text = table["text"]
            assert "".join(c.quote for c in [header,*rows]) == text
            for c in [header,*rows]:
                assert text[c.start-header.start:c.end-header.start] == c.quote
            # Reconstruct the prior grouping using the exact prior algorithm and
            # same text, normalization, model, competing documents and questions.
            old = [c for c in dense.chunks if c.source != "materials.csv"]
            for lo,hi in table_passage_spans(service.embedder,text):
                old.append(replace(header,id=sha256(f"legacy:{lo}:{hi}".encode()).hexdigest(),
                                   start=header.start+lo,end=header.start+hi,quote=text[lo:hi],
                                   part=header.part[:-len(HEADER)]+":table-row-span"))
            old_dense = build_prepared_index(service.embedder,MODEL["revision"],"materials",
                [(c,replace(c,quote=normalize_persian(c.quote,"persian.v2").text)) for c in old],
                schema="part-membership.v1",normalization="persian.v2")
            old_index = HybridIndex(old_dense,build_sparse_index(old_dense))
            report = []
            with closing(Llama(model_path=str(path),n_ctx=256,n_threads=2,n_threads_batch=2,
                               n_batch=32,n_gpu_layers=0,seed=0,verbose=False)) as llm:
                render=lambda q,chunks: render_evidence_prompt(q,[(c,0) for c in chunks])
                count=lambda p: len(llm.tokenize(p.encode(),special=True))
                for q,*target_row in CASES:
                    gold, = (c for c in rows if row_match(c.quote,tuple(target_row)))
                    old_gold, = (c for c in old if c.source=="materials.csv" and row_match(c.quote,tuple(target_row)))
                    before = old_index.search(service.embedder,MODEL["revision"],q,3,candidate_k=20)
                    v,after = search_active(service.db,"materials",q,3,embedder=service.embedder,
                        revision=MODEL["revision"],mode="hybrid",include_table_headers=True)
                    assert v==version
                    previous = select_context(q,(c for c,_ in before),30,8,llm.n_ctx(),
                                              render=render,count_tokens=count)
                    current = select_local_context(llm,q,(c for c,_ in after))
                    before_ids={c.id for c in previous.request.evidence} if previous.request else set()
                    after_ids={c.id for c in current.request.evidence} if current.request else set()
                    assert current.prompt_tokens+8<=256
                    if gold.id in after_ids:
                        assert header.id in after_ids
                    report.append({"old_rank":next((i for i,(c,_) in enumerate(before,1) if c.id==old_gold.id),None),
                                   "new_rank":next((i for i,(c,_) in enumerate(after,1) if c.id==gold.id),None),
                                   "old_gold_retained":old_gold.id in before_ids,
                                   "new_gold_and_header_retained":{gold.id,header.id}<=after_ids,
                                   "old_prompt_tokens":previous.prompt_tokens,"new_prompt_tokens":current.prompt_tokens,
                                   "old_dropped":len(previous.dropped_ids),"new_dropped":len(current.dropped_ids)})
            result={"scope":"same authored DEV row cases, old/new controlled, actual Qwen tokenizer, no generation",
                    "model_revision":MODEL["revision"],"qwen_sha256":QWEN["sha256"],
                    "llama_cpp_version":llama_version,"context_limit":256,"reserved_tokens":8,
                    "old_members":len(old),"new_members":len(dense.chunks),"rows":len(rows),
                    "cases":report,"stage_seconds":stage_seconds,
                    "elapsed_seconds":perf_counter()-start,"peak_rss_kib_linux":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}
        finally:
            service.close()
    receipt.parent.mkdir(parents=True,exist_ok=True)
    receipt.write_text(json.dumps(result,indent=2))
    print(json.dumps(result))
    print("PASS: real E5 individual rows, original spans, linked headers, exact GGUF tokenizer budget")


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("action",choices=["download","run"])
    p.add_argument("--target",type=Path,required=True)
    p.add_argument("--qwen",type=Path,required=True)
    p.add_argument("--receipt",type=Path)
    a=p.parse_args()
    if a.action=="download":
        download(a.qwen)
    else:
        run(a.target,a.qwen,a.receipt)
