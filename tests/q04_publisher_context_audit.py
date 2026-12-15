"""Fixed publisher DEV: isolate chunk coverage, ranking, prompt budget and selector.

The previous real Qwen outputs are read from their immutable receipt; no
duplicate generation. Candidate windows and cross-encoder decisions are
experimental and do not change the active product or the held-out test.
Only hashes, coordinates, case IDs and metrics leave the disposable runner.
"""
import argparse
from contextlib import closing
from dataclasses import asdict,replace
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import resource
from tempfile import TemporaryDirectory
from time import perf_counter

from q02_q04_article_review import QRELS, PINS, digest, fact_matches, split_reference, citation_exact
from check_q06_offline_install import prove_isolation

ROOT=Path(__file__).resolve().parents[1]
PRIOR=ROOT/"docs/reports/execution/2026-12-15_Q02_Q04_PUBLISHER_REVIEW_RECEIPT.json"


def prepare(work):
    from bs4 import BeautifulSoup
    from q02_public_pdf_benchmark import fetch,abstract_from_html
    previous=json.loads(PRIOR.read_text())["receipt"]
    assert previous["qrels_sha256"]==digest(QRELS.read_bytes())
    folder=work/"abstracts"
    folder.mkdir(mode=0o700)
    for pin,source in zip(previous["articles"],json.loads(PINS.read_text())["articles"],strict=True):
        assert pin["doi"]==source["doi"] and pin["abstract_status"]=="verified"
        html=fetch(source["html"],2*1024**2)
        reference=abstract_from_html(html,doi=source["doi"])
        assert digest(reference.encode())==pin["reference_sha256"]==source["reference_sha256"]
        titles=BeautifulSoup(html,"html.parser").find_all("h1")
        assert len(titles)==1
        title=titles[0].get_text(" ",strip=True)
        text=f"# {title}\n\nDOI: {source['doi']}\n\nPublisher: {source['html']}\n\nLicense: CC BY 4.0; normalized abstract only, not full PDF.\n\n"+"\n\n".join(split_reference(reference))+"\n"
        raw=text.encode()
        assert digest(raw)==pin["abstract_md_sha256"],"prior_markdown_drift"
        (folder/pin["abstract_file"]).write_bytes(raw)
    print("PINNED_ABSTRACTS_VERIFIED",flush=True)


def span_candidate(dense,docs,embedder):
    """Experimental longer windows on the same plain Markdown block; no fabricated quote."""
    from local_rag import chunk_spans,normalize
    from knowledge import normalize_persian
    from factory_validation import check_embedding_limits
    by_group={}
    for chunk in dense.chunks:
        by_group.setdefault((chunk.source,chunk.line),[]).append(chunk)
    prepared=[]
    fallbacks=0
    for (name,line),old in by_group.items():
        block=docs[name]["sidecar"]["blocks"][line-1]
        text=block["text"]
        offset=block["original_range"][0]
        if block["type"]!="paragraph" or len(old)==1:
            candidates=old
        else:
            candidates=[]
            for lo,hi in chunk_spans(text,640,96):
                quote=text[lo:hi]
                identity=sha256(f"{name}:{old[0].sha256}:{line}:{lo}:{hi}:window640.dev1".encode()).hexdigest()
                candidates.append(replace(old[0],id=identity,start=offset+lo,end=offset+hi,quote=quote))
            try:
                check_embedding_limits(embedder,("passage: "+normalize(normalize_persian(c.quote,"persian.v2").text) for c in candidates))
            except ValueError as exc:
                if str(exc)!="embedding_block_too_long":
                    raise
                candidates=old
                fallbacks+=1
        for c in candidates:
            assert citation_exact(asdict(c),docs)
            prepared.append((c,replace(c,quote=normalize_persian(c.quote,"persian.v2").text)))
    return prepared,fallbacks


def rank(hits,case):
    return next((i for i,(c,_) in enumerate(hits,1) if witness(c,case)),None)


def witness(c,case):
    return c.source==f"publisher-{case['source']}-abstract.md" and fact_matches(c.quote,case)


def stage(work,service,previous):
    corpus="publisher-abstracts"
    service.create_corpus(corpus,"Pinned publisher abstract DEV only")
    job=service.new_upload(corpus)
    for pin in previous["articles"]:
        name=pin["abstract_file"]
        raw=(work/"abstracts"/name).read_bytes()
        assert digest(raw)==pin["abstract_md_sha256"]
        service.upload(job["id"],name,len(raw),BytesIO(raw))
    service.start_conversion(job["id"])
    service.worker.join(timeout=100)
    state=service.get(job["id"])
    assert state["phase"]=="converted",state.get("error")
    docs={}
    for ident in state["documents"]:
        doc,side,md=service.get_document(ident)
        name=doc["source"]["name"]
        assert md.read_bytes()==(work/"abstracts"/name).read_bytes()
        assert doc["status"]=="converted" and not side["warnings"]
        service.review(ident,doc["revision"],reviewer="CI byte verification",note="Pinned CC BY abstract bytes only; not human review of complete PDF",approve=True)
        docs[name]={"document":doc,"sidecar":side}
    assert len(docs)==2
    from knowledge_versions import move_active
    built=service.build(corpus,"replace",state["documents"],None)
    service.worker.join(timeout=100)
    status=service.get(built["id"])
    assert status["phase"]=="staged",status.get("error")
    version=status["draft"]["id"]
    service.activation_guard(version,None,False)
    move_active(service.db,version,None,lambda *_:"Ephemeral pinned abstract DEV")
    return corpus,version,docs


def decision(ranking,case):
    # Fixed zero-logit sign probe, not a calibrated entailment score or a
    # product threshold. No optimization on these cases.
    chosen=ranking[0] if ranking and ranking[0][1]>0 else None
    status="answered" if chosen else "no_evidence"
    matched=(chosen is None) if case["source"] is None else bool(chosen and witness(chosen[0],case))
    return {"status":status,"case_match":matched,"top_score":ranking[0][1] if ranking else None,
            "second_score":ranking[1][1] if len(ranking)>1 else None,
            "selected_sha256":digest(chosen[0].quote.encode()) if chosen else None}


def context_audit(llm,question,hits,case):
    from generation_context import select_local_context
    selected=select_local_context(llm,question,(c for c,_ in hits))
    chunks=selected.request.evidence if selected.request else ()
    return {"candidate_count":len(hits),"context_count":len(chunks),
            "witness_in_context":any(witness(c,case) for c in chunks),
            "prompt_tokens":selected.prompt_tokens,"dropped_count":len(selected.dropped_ids)}


def run(work,host_namespace,receipt):
    os.environ.update(HF_HUB_OFFLINE="1",TRANSFORMERS_OFFLINE="1",ARVAN_GATEWAY_API_KEY="")
    isolation=prove_isolation(host_namespace)
    from factory_jobs import FactoryJobs
    from factory_validation import load_pinned_gguf
    from knowledge_versions import active_dense_index,search_active
    from knowledge_dense import build_prepared_index
    from knowledge_sparse import build_sparse_index
    from knowledge_hybrid import HybridIndex
    from knowledge_rerank import load_reranker,RERANK_REVISION,rerank
    from light_runtime import THREADS,BATCH_SIZE
    models=json.loads((ROOT/"packaging/model-manifest.json").read_text())["models"]
    revision=models["e5"]["revision"]
    previous=json.loads(PRIOR.read_text())["receipt"]
    cases=json.loads(QRELS.read_text())
    assert digest(QRELS.read_bytes())==previous["qrels_sha256"]
    prior={c["case"]:c for c in previous["cases"]}
    began=perf_counter()
    with TemporaryDirectory() as tmp:
        service=FactoryJobs(Path(tmp)/"factory",Path(tmp)/"registry.sqlite3",e5=work/"model"/revision)
        try:
            corpus,version,docs=stage(work,service,previous)
            dense=active_dense_index(service.db,corpus)
            assert len(dense.chunks)==previous["members"]
            for c in dense.chunks:
                assert citation_exact(asdict(c),docs)
            prepared,fallbacks=span_candidate(dense,docs,service.embedder)
            expanded=build_prepared_index(service.embedder,revision,corpus,prepared,
                         schema="part-membership.v1",normalization="persian.v2")
            indexes={"baseline":dense,"window640":expanded}
            sparse={k:build_sparse_index(v) for k,v in indexes.items()}
            rows=[]
            pools={}
            # Use actual production tokenizer and context builder, but do not
            # replay the already measured and unsuccessful generation.
            with closing(load_pinned_gguf(work/"qwen"/models["qwen"]["filename"],n_ctx=2048,
                    n_threads=THREADS,n_threads_batch=THREADS,n_batch=BATCH_SIZE,n_gpu_layers=0,verbose=False)) as llm:
                for case in cases:
                    q=case["question"]
                    name=f"publisher-{case['source']}-abstract.md"
                    source_blocks=docs.get(name,{}).get("sidecar",{}).get("blocks",[])
                    row={"case":case["id"],"expected_answer":case["source"] is not None,
                         "source_block_gold":sum(fact_matches(b["text"],case) for b in source_blocks),
                         "prior_chat_status":prior[case["id"]]["status"],"prior_chat_match":prior[case["id"]]["case_match"],
                         "arms":{}}
                    for arm,index in indexes.items():
                        t=perf_counter()
                        lexical=sparse[arm].search(q,len(index.chunks))
                        semantic=next(index.search(service.embedder,revision,[q],len(index.chunks)))
                        hybrid=HybridIndex(index,sparse[arm]).search(service.embedder,revision,q,20,candidate_k=20)
                        if arm=="baseline":
                            actual_v,actual=search_active(service.db,corpus,q,with_epoch=False,include_table_headers=True)
                            assert actual_v==version and actual==lexical[:5]
                        gold=[c for c in index.chunks if witness(c,case)]
                        armrow={"gold_chunks":len(gold),"gold_ranges":[{"line":c.line,"start":c.start,"end":c.end} for c in gold],
                                "sparse_rank":rank(lexical,case),"dense_rank":rank(semantic,case),
                                "hybrid_rank":rank(hybrid,case),
                                "sparse_context":context_audit(llm,q,lexical[:5],case),
                                "hybrid_context":context_audit(llm,q,hybrid[:5],case),
                                "retrieval_seconds":perf_counter()-t}
                        row["arms"][arm]=armrow
                        pools[case["id"],arm]=hybrid
                    rows.append(row)
                    print("CONTEXT_CASE "+json.dumps(row),flush=True)
            # A different model/decision family: relevance scoring without
            # autoregressive label generation. Same fixed hybrid candidate pool.
            score=load_reranker(work/"reranker"/RERANK_REVISION)
            for case,row in zip(cases,rows,strict=True):
                for arm in indexes:
                    t=perf_counter()
                    ranking=rerank(case["question"],pools[case["id"],arm],score,20)
                    assert all(citation_exact(asdict(c),docs) for c,_ in ranking)
                    row["arms"][arm]["rerank"]={"rank":rank(ranking,case),
                        "seconds":perf_counter()-t,**decision(ranking,case)}
            result={"scope":"fixed publisher-abstract DEV only; lexical anchor+number proxy, not human semantic or full article evaluation",
                "prior_run":49549642302,"prior_generation_not_repeated":True,"qrels_sha256":digest(QRELS.read_bytes()),
                "isolation":isolation,"models":{"e5":revision,"qwen_tokenizer_sha256":models["qwen"]["sha256"],"reranker":RERANK_REVISION},
                "members":{k:len(v.chunks) for k,v in indexes.items()},"window_token_limit_fallbacks":fallbacks,
                "cases":rows,"peak_rss_kib":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                "elapsed_seconds":perf_counter()-began,"new_api_dispatches":0}
            for arm in indexes:
                positive=[x["arms"][arm] for x in rows if x["expected_answer"]]
                result.setdefault("summary",{})[arm]={"gold_available":sum(x["gold_chunks"]>0 for x in positive),
                    "sparse_at5":sum(x["sparse_rank"] is not None and x["sparse_rank"]<=5 for x in positive),
                    "sparse_context":sum(x["sparse_context"]["witness_in_context"] for x in positive),
                    "hybrid_at20":sum(x["hybrid_rank"] is not None for x in positive),
                    "rerank_at1":sum(x["rerank"]["rank"]==1 for x in positive),
                    "rerank_zero_logit_match":sum(x["arms"][arm]["rerank"]["case_match"] for x in rows),
                    "false_answers":sum(not x["expected_answer"] and x["arms"][arm]["rerank"]["status"]=="answered" for x in rows),
                    "false_abstentions":sum(x["expected_answer"] and x["arms"][arm]["rerank"]["status"]=="no_evidence" for x in rows)}
            receipt.write_text(json.dumps(result,ensure_ascii=False,indent=2))
            print("CONTEXT_AUDIT "+json.dumps(result,ensure_ascii=False),flush=True)
        finally:
            service.close()


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("action",choices=("prepare","run"))
    p.add_argument("--work",type=Path,required=True)
    p.add_argument("--host-namespace")
    p.add_argument("--receipt",type=Path)
    a=p.parse_args()
    if a.action=="prepare":
        prepare(a.work)
    else:
        run(a.work,a.host_namespace,a.receipt)
