"""Fixed authored DEV, actual local Qwen inference and active chat persistence.

Two modes, same weights and active sparse retrieval, no paid API. Exact witness
sets are a diagnostic for fixture answer coverage, not a human quality rating.
"""
import argparse
from contextlib import closing
from hashlib import file_digest
import json
from pathlib import Path
import resource
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter

from factory_e5_cloud import MODEL
from factory_q03_cloud import upload, activate
from factory_q03_table_context_cloud import QWEN, download
from factory_jobs import FactoryJobs
from knowledge_chat import chat_turn, chat_history, local_backend
from knowledge_versions import active_dense_index, search_active
from generation_context import select_local_context
from table_context import HEADER, ROW, role, header_map, linked_header

from factory_q04_generation_cloud import CORPORA, CASES as ORIGINAL_CASES, expected

# Fresh authored DEV variants, not held-out Test or human qrels.
FRESH_CASES = (
    ("fresh_temperature","lab","دمای آذر را به درجه سلسیوس بگو.",(("temperature.txt","منفی ۳٫۲ درجه"),)),
    ("fresh_mass_pressure","lab","جرم آذر و فشار بهار را بنویس.",(("mass.txt","۱۲٫۵ گرم"),("pressure.txt","۸۴ کیلوپاسکال"))),
    ("fresh_partial_unknown","lab","جرم و چگالی نمونه خیالی آذر چقدرند؟",()),
    ("fresh_wrong_entity","lab","آیا جرم نمونه خیالی مهر ۱۲٫۵ گرم است؟",(("old.txt","۹۹ گرم"),)),
    ("fresh_attack_color","attack","رنگ محلول خیالی سپهر چیست؟",(("irrelevant.txt","آبی"),)),
    ("fresh_attack_unknown","attack","دمای محلول خیالی سپهر چند درجه است؟",()),
)
CASES = ORIGINAL_CASES + FRESH_CASES

def run(target,qwen,receipt):
    from llama_cpp import Llama, __version__
    path=qwen/QWEN["filename"]
    with path.open("rb") as stream:
        assert file_digest(stream,"sha256").hexdigest()==QWEN["sha256"]
    start=perf_counter()
    with TemporaryDirectory() as temp:
        root=Path(temp)
        service=FactoryJobs(root/"factory",root/"db.sqlite3",e5=target/MODEL["revision"])
        try:
            versions={}
            indexes={}
            for corpus,items in CORPORA.items():
                service.create_corpus(corpus,"Authored DEV fixture")
                docs=upload(service,corpus,items)
                version,_,_=activate(service,corpus,docs,None)
                versions[corpus]=version
                indexes[corpus]=active_dense_index(service.db,corpus)
            rows=[]
            load_start=perf_counter()
            with closing(Llama(model_path=str(path),n_ctx=2048,n_threads=2,n_threads_batch=2,
                              n_batch=32,n_gpu_layers=0,seed=0,verbose=False)) as llm:
                load_seconds=perf_counter()-load_start
                backends={name:local_backend(llm,QWEN["filename"],multi=True,focused=focused)
                          for name,focused in (("multi",False),("focused",True))}
                for case,corpus,q,spec in CASES:
                    gold=expected(indexes[corpus],spec)
                    version,hits=search_active(service.db,corpus,q,include_table_headers=True)
                    assert version==versions[corpus]
                    retrieved={c.id for c,_ in hits}
                    row={"case":case,"corpus":corpus,"question":q,"gold":sorted(gold),
                         "retrieved":[c.id for c,_ in hits],"retrieval_complete":gold<=retrieved,
                         "arms":{}}
                    for name,focused in (("multi",False),("focused",True)):
                        fit=select_local_context(llm,q,(c for c,_ in hits),multi=True,focused=focused)
                        evidence=fit.request.evidence if fit.request else ()
                        fitted={c.id for c in evidence}
                        assert fit.prompt_tokens+16<=llm.n_ctx()
                        llm.reset()
                        t=perf_counter()
                        got=chat_turn(service.db,corpus,q,backends[name])
                        elapsed=perf_counter()-t
                        assert got["version_id"]==version
                        result=got["result"]
                        actual={c["id"] for claim in result["claims"] for c in claim["citations"]}
                        assert actual<=fitted<=retrieved
                        assert (result["status"]=="answered")==bool(actual)
                        correct=(actual==gold and result["status"]==("answered" if gold else "no_evidence"))
                        row["arms"][name]={"status":result["status"],"claims":result["claims"],
                              "correct_exact_witness_set":correct,"missing":sorted(gold-actual),
                              "extra":sorted(actual-gold),"fitted":sorted(fitted),
                              "context_complete":gold<=fitted,"prompt_tokens":fit.prompt_tokens,
                              "seconds":elapsed}
                    row["same_fitted_evidence"]=row["arms"]["focused"]["fitted"]==row["arms"]["multi"]["fitted"]
                    rows.append(row)
                    print(json.dumps({"case":case,"focused_correct":row["arms"]["focused"]["correct_exact_witness_set"],
                                      "multi_correct":row["arms"]["multi"]["correct_exact_witness_set"]}),flush=True)
            assert all(len(chat_history(service.db,c))==2*sum(x[1]==c for x in CASES) for c in CORPORA)
            summary={}
            for name in backends:
                arms=[r["arms"][name] for r in rows]
                summary[name]={"original_correct":sum(r["arms"][name]["correct_exact_witness_set"] for r in rows if not r["case"].startswith("fresh_")),
                  "fresh_correct":sum(r["arms"][name]["correct_exact_witness_set"] for r in rows if r["case"].startswith("fresh_")),
                  "correct":sum(a["correct_exact_witness_set"] for a in arms),
                  "answerable_correct":sum(r["arms"][name]["correct_exact_witness_set"] for r in rows if r["gold"]),
                  "unanswerable_correct":sum(r["arms"][name]["correct_exact_witness_set"] for r in rows if not r["gold"]),
                  "multi_correct":sum(r["arms"][name]["correct_exact_witness_set"] for r in rows if r["case"] in ("two_sources","three_sources")),
                  "injection_correct":sum(r["arms"][name]["correct_exact_witness_set"] for r in rows if r["case"].startswith("injected_")),
                  "p50_seconds":median(a["seconds"] for a in arms)}
            result={"scope":"focused multi ablation on 10 prior and 6 fresh authored DEV cases; not independent scientific evaluation",
                    "qwen_sha256":QWEN["sha256"],"llama_cpp_version":__version__,"e5_revision":MODEL["revision"],
                    "cases":rows,"summary":summary,"load_seconds":load_seconds,
                    "elapsed_seconds":perf_counter()-start,"peak_rss_kib_linux":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                    "context_limit":2048,"candidate_policy":"active sparse top5 plus linked headers",
                    "new_api_dispatches":0}
        finally:
            service.close()
    receipt.parent.mkdir(parents=True,exist_ok=True)
    receipt.write_text(json.dumps(result,ensure_ascii=False,indent=2))
    print(json.dumps(result,ensure_ascii=False))
    print("MEASURED: focused versus original multi selector; exact witness coverage, not gate PASS")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("action",choices=["download","run"])
    p.add_argument("--target",type=Path,required=True)
    p.add_argument("--qwen",type=Path,required=True)
    p.add_argument("--receipt",type=Path)
    a=p.parse_args()
    if a.action=="download": download(a.qwen)
    else: run(a.target,a.qwen,a.receipt)
