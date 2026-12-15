"""One research candidate: Persian span QA vs calibrated relevance.

Fixed old authored DEV plus separately authored group-disjoint holdout, and
previously pinned publisher-abstract DEV. No Qwen replay, no production switch.
"""
import argparse
from dataclasses import asdict
from hashlib import sha1,sha256,file_digest
import json
from pathlib import Path
import re
import resource
from tempfile import TemporaryDirectory
from time import perf_counter
from unicodedata import decimal
import os

from qa_span import best_span,select_proposal,source_range
from q04_publisher_context_audit import prepare as prepare_abstracts,stage,PRIOR,QRELS,witness
from q02_q04_article_review import citation_exact,digest
from check_q06_offline_install import prove_isolation

ROOT=Path(__file__).resolve().parents[1]
DEV=ROOT/"tests/q04-model-dev.json"
DEV_ANS=ROOT/"tests/q04-span-dev-answers.json"
HOLDOUT=ROOT/"tests/q04-span-holdout.json"
REPO="tarane8/Finetuned-ParsBERT-on-PersianQA"
REVISION="beb22fc65409fdf2ee21d22e8b7c8cd879b81f45"
FILES={"config.json","model.safetensors","tokenizer.json","tokenizer_config.json","special_tokens_map.json","vocab.txt"}
REQUIRED={"config.json","model.safetensors","tokenizer.json","tokenizer_config.json"}


def acquire(work):
    """Capture immutable revision from publisher metadata; verify every acquired file.
    This is first-time research acquisition, not an independently pinned release.
    Never accept pickle or executable code, and do not send corpus or questions.
    """
    from huggingface_hub import HfApi,snapshot_download
    info=HfApi().model_info(REPO,revision=REVISION,files_metadata=True,token=False)
    assert info.sha==REVISION
    assert info.card_data and info.card_data.license=="apache-2.0","candidate_license_unverified"
    assert info.pipeline_tag=="question-answering"
    files={f.rfilename:f for f in info.siblings if f.rfilename in FILES}
    assert REQUIRED<=set(files), {"missing":sorted(REQUIRED-set(files))}
    assert sum(f.size for f in files.values())<800*1024**2, "candidate_size_limit"
    assert files["model.safetensors"].lfs and re.fullmatch(r"[a-f0-9]{64}",files["model.safetensors"].lfs.sha256)
    folder=work/"qa"/info.sha
    snapshot_download(REPO,revision=info.sha,token=False,allow_patterns=sorted(files),local_dir=folder,max_workers=2)
    pins={}
    for name,f in files.items():
        path=folder/name
        assert path.stat().st_size==f.size and path.is_file()
        with path.open("rb") as stream:
            digest_value=file_digest(stream,"sha256").hexdigest()
        if f.lfs:
            assert digest_value==f.lfs.sha256
        else:
            assert sha1(b"blob "+str(f.size).encode()+b"\0"+path.read_bytes()).hexdigest()==f.blob_id
        pins[name]={"sha256":digest_value,"bytes":f.size}
    config=json.loads((folder/"config.json").read_text())
    assert config["model_type"]=="bert" and "BertForQuestionAnswering" in config["architectures"]
    assert not config.get("auto_map")
    manifest={"repository":REPO,"revision":info.sha,"license":"apache-2.0","files":pins,
              "verification":"HF commit, LFS SHA256 and Git blob identities; no pickle; first acquisition"}
    (work/"qa-manifest.json").write_text(json.dumps(manifest,indent=2))
    print("QA_MODEL_PIN "+json.dumps(manifest),flush=True)


def load(work):
    from light_runtime import configure_torch
    from transformers import AutoTokenizer,AutoModelForQuestionAnswering
    manifest=json.loads((work/"qa-manifest.json").read_text())
    assert manifest["repository"]==REPO and manifest["license"]=="apache-2.0"
    assert manifest["revision"]==REVISION
    assert REQUIRED<=set(manifest["files"])<=FILES
    path=work/"qa"/manifest["revision"]
    assert {p.name for p in path.iterdir() if p.name!=".cache"}==set(manifest["files"])
    for name,meta in manifest["files"].items():
        f=path/name
        assert f.stat().st_size==meta["bytes"]
        with f.open("rb") as stream:
            assert file_digest(stream,"sha256").hexdigest()==meta["sha256"]
    torch=configure_torch()
    tokenizer=AutoTokenizer.from_pretrained(str(path),local_files_only=True,trust_remote_code=False,use_fast=True)
    model,loading=AutoModelForQuestionAnswering.from_pretrained(str(path),local_files_only=True,
                trust_remote_code=False,use_safetensors=True,output_loading_info=True)
    assert not loading["missing_keys"] and not loading["mismatched_keys"] and not loading["error_msgs"],"qa_incomplete_weights"
    model=model.eval()
    assert tokenizer.is_fast and model.config.model_type=="bert" and model.config.num_labels==2
    return manifest,tokenizer,model,torch


def propose(tokenizer,model,torch,question,quote,orientation,title=""):
    from light_runtime import checkpoint
    checkpoint()
    prefix=title+"\n" if title else ""
    context=prefix+quote
    if len(context)+len(question)>65536:
        raise ValueError("qa_pair_too_long")
    first,second,seq=(context,question,0) if orientation=="context-first" else (question,context,1)
    enc=tokenizer(first,second,return_offsets_mapping=True,return_tensors="pt",
                  truncation=False,verbose=False)
    if enc["input_ids"].shape[1]>min(512,model.config.max_position_embeddings):
        return None
    sequence=enc.sequence_ids()
    offsets=[tuple(x) for x in enc.pop("offset_mapping")[0].tolist()]
    cls=(enc["input_ids"][0]==tokenizer.cls_token_id).nonzero().flatten().tolist()
    if cls!=[0]:
        raise ValueError("qa_cls_position_invalid")
    with torch.inference_mode():
        out=model(**enc)
    p=best_span(quote,offsets,sequence,out.start_logits[0].tolist(),out.end_logits[0].tolist(),
                context_sequence=seq,cls_index=0,prefix_length=len(prefix))
    if p:
        assert quote[p.start:p.end]==p.text
    return p


def canonical(s):
    # No removal of sign, unit, decimal mark, or punctuation; allow digit script,
    # whitespace, Persian letter form and ZWNJ differences only.
    return " ".join("".join(str(decimal(c)) if c.isdecimal() else c for c in s)
                    .replace("\u200c"," ").replace("ي","ی").replace("ك","ک").split())


def grade(case,selected,proposal=None):
    if selected is None:
        return {"answered":False,"match":not case["gold"],"witness_match":not case["gold"],
                "unsupported":False,"false_abstention":bool(case["gold"])}
    correct_witness=case["gold"]==[selected+1]
    exact=correct_witness and (proposal is None or canonical(proposal.text) in
              {canonical(a) for a in case["answers"]})
    return {"answered":True,"match":exact,"witness_match":correct_witness,
            "unsupported":not exact,"false_abstention":False}


def choose_threshold(rows,kind):
    # Predeclared conservative selection: minimize unsupported DEV answers,
    # then maximize correct answered DEV cases; ties prefer lower cutoff.
    grid=[0,2,4,6,8,10,12,16,20,None]
    candidates=[]
    for threshold in grid:
        grades=[]
        for case,scores in rows:
            if kind=="qa":
                chosen=select_proposal(scores,threshold)
                grades.append(grade(case,chosen[0],chosen[1]) if chosen else grade(case,None))
            else:
                index=max(range(len(scores)),key=lambda i:scores[i])
                selected=index if threshold is not None and scores[index]>threshold else None
                grades.append(grade(case,selected))
        bad=sum(x["unsupported"] for x in grades)
        good=sum(x["answered"] and x["match"] for x in grades)
        candidates.append(((bad,-good,float("inf") if threshold is None else threshold),threshold,
                           {"unsupported":bad,"correct_answered":good,"matches":sum(x["match"] for x in grades)}))
    candidates.sort(key=lambda x:x[0])
    _,threshold,result=candidates[0]
    return threshold,result


def dev_cases():
    dev=json.loads(DEV.read_text())
    answers=json.loads(DEV_ANS.read_text())
    assert set(answers)=={c["id"] for c in dev}
    dev=[{**c,"answers":answers[c["id"]],"group":"prior-authored-dev"} for c in dev]
    for c in dev:
        validate_case(c)
    return dev


def heldout_cases(dev):
    held=[]
    for group in json.loads(HOLDOUT.read_text()):
        for c in group["cases"]:
            held.append({**c,"evidence":group["evidence"],"group":group["group"],"id":group["group"]+":"+c["id"]})
    for c in held:
        validate_case(c)
    assert set(x["group"] for x in dev).isdisjoint(x["group"] for x in held)
    assert {digest(e.encode()) for c in dev for e in c["evidence"]}.isdisjoint(
           digest(e.encode()) for c in held for e in c["evidence"])
    return held


def validate_case(c):
    assert len(set(c["gold"]))==len(c["gold"]) and all(1<=n<=len(c["evidence"]) for n in c["gold"])
    if len(c["gold"])==1:
        assert any(canonical(a) in canonical(c["evidence"][c["gold"][0]-1]) for a in c["answers"])


def evaluate_fixed(rows,kind,threshold):
    results=[]
    for case,scores in rows:
        if kind=="qa":
            chosen=select_proposal(scores,threshold)
            row=grade(case,chosen[0],chosen[1]) if chosen else grade(case,None)
            row["selection"]=None if chosen is None else chosen[0]+1
            row["span"]=None if chosen is None else asdict(chosen[1])
            row["margins"]=[p.margin if p else None for p in scores]
        else:
            index=max(range(len(scores)),key=lambda i:scores[i])
            selected=index if threshold is not None and scores[index]>threshold else None
            row=grade(case,selected)
            row.update(selection=None if selected is None else selected+1,scores=scores)
        results.append({"case":case["id"],"group":case["group"],"expected_answer":bool(case["gold"]),**row})
    return {"cases":results,"matches":sum(r["match"] for r in results),
            "correct_answered":sum(r["answered"] and r["match"] for r in results),
            "unsupported":sum(r["unsupported"] for r in results),
            "false_answers":sum(r["answered"] and not r["expected_answer"] for r in results),
            "false_abstentions":sum(r["false_abstention"] for r in results)}


def run(work,host_namespace,receipt):
    os.environ.update(HF_HUB_OFFLINE="1",TRANSFORMERS_OFFLINE="1",ARVAN_GATEWAY_API_KEY="")
    isolation=prove_isolation(host_namespace)
    from knowledge_rerank import load_reranker,RERANK_REVISION
    from factory_jobs import FactoryJobs
    from knowledge_versions import search_active
    begin=perf_counter()
    dev=dev_cases()
    # Read no held-out labels until all DEV calibration choices are locked.
    cross=load_reranker(work/"reranker"/RERANK_REVISION)
    relevance_dev=[(c,cross([(c["question"],e) for e in c["evidence"]])) for c in dev]
    rel_threshold,rel_cal=choose_threshold(relevance_dev,"relevance")
    qa_rows={}
    options=[]
    acquisition=json.loads((work/"qa-acquisition.json").read_text())
    manifest=None
    qa_status=acquisition["qa_status"]
    if qa_status=="verified":
        try:
            manifest,tokenizer,model,torch=load(work)
        except (ValueError,AssertionError,OSError,RuntimeError) as exc:
            qa_status="BLOCKED_LOAD_"+type(exc).__name__
            print("QA_LOAD_BLOCKED "+qa_status,flush=True)
        else:
            qa_status="MEASURED"
            for orientation in ("question-first","context-first"):
                rows=[(c,[propose(tokenizer,model,torch,c["question"],e,orientation) for e in c["evidence"]]) for c in dev]
                threshold,cal=choose_threshold(rows,"qa")
                qa_rows[orientation]=rows
                options.append(((cal["unsupported"],-cal["correct_answered"],orientation),orientation,threshold,cal))
            options.sort(key=lambda x:x[0])
            _,orientation,threshold,cal=options[0]
    frozen={"qa":({"orientation":orientation,"threshold":threshold,"calibration":cal} if qa_status=="MEASURED" else None),
            "relevance":{"threshold":rel_threshold,"calibration":rel_cal},
            "dev_sha256":digest(DEV.read_bytes()),"dev_answers_sha256":digest(DEV_ANS.read_bytes()),
            "holdout_sha256":digest(HOLDOUT.read_bytes()),
            "rule":"minimize unsupported DEV answers, maximize correct answered; fixed grid; no holdout tuning"}
    print("FROZEN_POLICY "+json.dumps(frozen),flush=True)
    result={"scope":"authored group-disjoint holdout, not independent human or final G2; publisher abstract DEV only; no product default change",
            "model":manifest,"qa_status":qa_status,"acquisition":acquisition,"isolation":isolation,"frozen":frozen,
            "dev":{"relevance":evaluate_fixed(relevance_dev,"relevance",rel_threshold)},
            "qa_orientation_dev":[{"orientation":o,"threshold":t,"calibration":v} for _,o,t,v in options],
            "new_api_dispatches":0}
    held=heldout_cases(dev)
    result["holdout"]={
        "relevance":evaluate_fixed([(c,cross([(c["question"],e) for e in c["evidence"]])) for c in held],"relevance",rel_threshold)}
    if qa_status=="MEASURED":
        result["dev"]["qa"]=evaluate_fixed(qa_rows[orientation],"qa",threshold)
        result["holdout"]["qa"]=evaluate_fixed([(c,[propose(tokenizer,model,torch,c["question"],e,orientation) for e in c["evidence"]]) for c in held],"qa",threshold)
    # Use previously measured publisher cross-encoder logits, not a replay.
    old=json.loads((ROOT/"docs/reports/execution/2026-12-15_Q04_PUBLISHER_CONTEXT_DIAGNOSIS_RECEIPT.json").read_text())["receipt"]
    applied=[]
    for row in old["cases"]:
        score=row["arms"]["baseline"]["rerank"]["top_score"]
        answered=rel_threshold is not None and score>rel_threshold
        match=(row["arms"]["baseline"]["rerank"]["rank"]==1 if answered else not row["expected_answer"])
        applied.append({"case":row["case"],"answered":answered,"match":match,"unsupported":answered and not match,
                        "false_abstention":not answered and row["expected_answer"]})
    result["publisher_relevance_replay"]={"source_run":49564761422,"threshold":rel_threshold,"cases":applied,
        "matches":sum(x["match"] for x in applied),"unsupported":sum(x["unsupported"] for x in applied),
        "false_abstentions":sum(x["false_abstention"] for x in applied)}
    # Publisher stage uses actual E5, fixed source pins and previous qrels.
    # This is DEV, never used to alter the frozen threshold in this run.
    if qa_status=="MEASURED" and acquisition["publisher_status"]=="verified":
        previous=json.loads(PRIOR.read_text())["receipt"]
        qrels=json.loads(QRELS.read_text())
        assert digest(QRELS.read_bytes())==previous["qrels_sha256"]
        models=json.loads((ROOT/"packaging/model-manifest.json").read_text())["models"]
        with TemporaryDirectory() as temp:
            service=FactoryJobs(Path(temp)/"factory",Path(temp)/"registry.sqlite3",e5=work/"model"/models["e5"]["revision"])
            try:
                corpus,version,docs=stage(work,service,previous)
                titles={name:next((b["text"] for b in data["sidecar"]["blocks"] if b["type"]=="heading"),"")
                        for name,data in docs.items()}
                rows=[]
                for case in qrels:
                    q=case["question"]
                    v,hits=search_active(service.db,corpus,q,20,embedder=service.embedder,revision=models["e5"]["revision"])
                    assert v==version
                    row={"case":case["id"],"expected_answer":case["source"] is not None,"arms":{}}
                    for arm in ("quote","title_quote"):
                        proposals=[propose(tokenizer,model,torch,q,c.quote,orientation,
                            title=titles[c.source] if arm=="title_quote" else "") for c,_ in hits]
                        chosen=select_proposal(proposals,threshold)
                        out={"status":"no_evidence","witness_match":case["source"] is None,
                             "numeric_span_match":case["source"] is None,"candidate_count":len(hits)}
                        if chosen:
                            i,p=chosen
                            chunk=hits[i][0]
                            assert citation_exact(asdict(chunk),docs)
                            lo,hi=source_range(chunk,p)
                            expected=case.get("number")
                            # Numeric span proxy is stricter than witness co-occurrence.
                            nums=re.findall(r"(?<![\d.,/٫٬])\d+(?:[.,/٫٬]\d+)*(?![\d.,/٫٬])",canonical(p.text))
                            out.update(status="answered",witness_match=witness(chunk,case),
                                numeric_span_match=witness(chunk,case) and expected in nums,
                                margin=p.margin,chunk_sha256=digest(chunk.quote.encode()),span_sha256=digest(p.text.encode()),
                                source=chunk.source,line=chunk.line,start=lo,end=hi)
                        row["arms"][arm]=out
                    rows.append(row)
                result["publisher_dev"]={"cases":rows,"summary":{}}
                for arm in ("quote","title_quote"):
                    values=[row["arms"][arm] for row in rows]
                    result["publisher_dev"]["summary"][arm]={"witness_matches":sum(x["witness_match"] for x in values),
                        "numeric_span_matches":sum(x["numeric_span_match"] for x in values),
                        "false_answers":sum(x["status"]=="answered" and not row["expected_answer"] for x,row in zip(values,rows))}
            finally:
                service.close()
    else:
        result["publisher_dev"]={"status":"NOT_RUN_QA_OR_SOURCE_UNAVAILABLE"}
    result.update(elapsed_seconds=perf_counter()-begin,peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    receipt.write_text(json.dumps(result,ensure_ascii=False,indent=2))
    print("SPAN_QA_FINAL "+json.dumps(result,ensure_ascii=False),flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("action",choices=("acquire","run"))
    p.add_argument("--work",type=Path,required=True)
    p.add_argument("--host-namespace")
    p.add_argument("--receipt",type=Path)
    args=p.parse_args()
    if args.action=="acquire":
        status={"qa_status":"NOT_RUN","publisher_status":"NOT_RUN"}
        try:
            acquire(args.work)
        except Exception as exc:
            status["qa_status"]="BLOCKED_"+type(exc).__name__
            print("QA_ACQUISITION_BLOCKED "+status["qa_status"],flush=True)
        else:
            status["qa_status"]="verified"
            try:
                prepare_abstracts(args.work)
            except Exception as exc:
                status["publisher_status"]="BLOCKED_"+type(exc).__name__
                print("PUBLISHER_ACQUISITION_BLOCKED "+status["publisher_status"],flush=True)
            else:
                status["publisher_status"]="verified"
        (args.work/"qa-acquisition.json").write_text(json.dumps(status,indent=2))
        print("QA_ACQUISITION "+json.dumps(status),flush=True)
    else:
        run(args.work,args.host_namespace,args.receipt)
