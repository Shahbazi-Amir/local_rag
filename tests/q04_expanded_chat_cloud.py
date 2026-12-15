"""One new hypothesis on the previously missing candidate, actual product path.

Nine is the existing maximum local selector label count. No replay of the
other ten Qwen cases; compare context availability for all without inference.
"""
import argparse
from contextlib import closing
from dataclasses import asdict
import json
import os
from pathlib import Path
import resource
from tempfile import TemporaryDirectory
from time import perf_counter

from q04_publisher_context_audit import PRIOR,QRELS,stage,prepare,context_audit,witness,rank
from check_q06_offline_install import prove_isolation
from q02_q04_article_review import citation_exact,digest

ROOT=Path(__file__).resolve().parents[1]

def run(work,host_namespace,receipt):
    os.environ.update(HF_HUB_OFFLINE="1",TRANSFORMERS_OFFLINE="1",ARVAN_GATEWAY_API_KEY="")
    isolation=prove_isolation(host_namespace)
    from factory_jobs import FactoryJobs
    from factory_validation import load_pinned_gguf
    from knowledge_versions import search_active
    from knowledge_chat import chat_turn,chat_history,local_backend
    from light_runtime import THREADS,BATCH_SIZE
    models=json.loads((ROOT/"packaging/model-manifest.json").read_text())["models"]
    previous=json.loads(PRIOR.read_text())["receipt"]
    cases=json.loads(QRELS.read_text())
    assert previous["qrels_sha256"]==digest(QRELS.read_bytes())
    with TemporaryDirectory() as tmp:
        service=FactoryJobs(Path(tmp)/"factory",Path(tmp)/"db.sqlite3",e5=work/"model"/models["e5"]["revision"])
        try:
            corpus,version,docs=stage(work,service,previous)
            rows=[]
            chosen=next(c for c in cases if c["id"]=="a2_sample")
            with closing(load_pinned_gguf(work/"qwen"/models["qwen"]["filename"],n_ctx=2048,
                    n_threads=THREADS,n_threads_batch=THREADS,n_batch=BATCH_SIZE,n_gpu_layers=0,verbose=False)) as llm:
                for c in cases:
                    row={"case":c["id"],"expected_answer":c["source"] is not None}
                    for limit in (5,9):
                        v,hits=search_active(service.db,corpus,c["question"],limit,include_table_headers=True)
                        assert v==version
                        assert all(citation_exact(asdict(chunk),docs) for chunk,_ in hits)
                        row[str(limit)]={"rank":rank(hits,c),**context_audit(llm,c["question"],hits,c)}
                    rows.append(row)
                target=next(r for r in rows if r["case"]=="a2_sample")
                # Verify the known retrieval bottleneck, not semantic acceptance.
                assert not target["5"]["witness_in_context"] and target["9"]["witness_in_context"],target
                started=perf_counter()
                turn=chat_turn(service.db,corpus,chosen["question"],local_backend(llm,"Qwen2-1.5B-Instruct-Q4_K_M",candidate_limit=9))
                elapsed=perf_counter()-started
                assert turn["version_id"]==version and turn["retrieval_profile"]["candidate_limit"]==9
                citations=[c for claim in turn["result"]["claims"] for c in claim["citations"]]
                assert all(citation_exact(c,docs) for c in citations)
                assert chat_history(service.db,corpus)==json.loads(json.dumps([turn]))
                from local_rag import Chunk
                match=any(witness(Chunk(**c),chosen) for c in citations)
                result={"scope":"DEV context-only comparison all 11; one new real Qwen generation on missing witness a2_sample; no held-out or full PDF claim",
                    "qrels_sha256":digest(QRELS.read_bytes()),"isolation":isolation,"rows":rows,
                    "context_gold":{"5":sum(x["5"]["witness_in_context"] for x in rows if x["expected_answer"]),
                                    "9":sum(x["9"]["witness_in_context"] for x in rows if x["expected_answer"])},
                    "a2_sample":{"status":turn["result"]["status"],"case_match":match,"citation_count":len(citations),
                                 "citation_exact":True,"history_preserved":True,"seconds":elapsed},
                    "peak_rss_kib":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                    "new_api_dispatches":0}
            receipt.write_text(json.dumps(result,ensure_ascii=False,indent=2))
            print("EXPANDED_CHAT "+json.dumps(result,ensure_ascii=False),flush=True)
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
