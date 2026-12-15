"""Packaged Factory HTTP journey: real E5/GGUF, cold reopen, derivative export.

Two synthetic controls; optionally convert previously licensed, hash-pinned
complete public PDFs in a separate disposable corpus. Never fake an independent
review or bypass a mandatory correction. Network isolation is established by CI.
"""
import argparse
from contextlib import contextmanager
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import re
import select
import signal
import subprocess
import sys
from tempfile import TemporaryDirectory
from statistics import median, quantiles
from time import monotonic, sleep
from urllib.parse import urlencode
from urllib.request import Request, build_opener, ProxyHandler
from urllib.error import HTTPError
from zipfile import ZipFile

from smoke_core import ROOT, verify_sources

QUESTION = "جرم نمونه خیالی آذر چند گرم است؟"
TEXT = "جرم نمونه خیالی آذر برابر ۱۲٫۵ گرم است."
GARDEN = "باغ خیالی در فصل بهار شکوفه می‌دهد."


def latency_summary(turns):
    result={}
    for status in ("answered","no_evidence"):
        values=[row["seconds"] for row in turns if row["status"]==status]
        if values:
            result[status]={"count":len(values),"first_seconds":values[0],
                            "subsequent_p50_seconds":median(values[1:]) if len(values)>1 else None,
                            "p50_seconds":median(values),
                            "p95_seconds":quantiles(values,n=100,method="inclusive")[94] if len(values)>1 else None,
                            "max_seconds":max(values)}
    return result


@contextmanager
def session(root,e5,gguf,env):
    with (root/"stderr.txt").open("w+b") as errors:
        proc=subprocess.Popen([sys.executable,"-B",str(ROOT/"owner_pilot.py"),
            "factory","--workspace",str(root/"factory"),"--e5",str(e5),
            "--gguf",str(gguf),"--port","0"],cwd=ROOT,env=env,
            stdout=subprocess.PIPE,stderr=errors)
        try:
            assert select.select([proc.stdout],[],[],40)[0],"CLI startup timeout"
            url=proc.stdout.readline().decode().strip().rstrip("/")
            assert re.fullmatch(r"http://127\.0\.0\.1:\d+",url),"non-loopback CLI address"
            opener=build_opener(ProxyHandler({}))
            def request(path,data=None,headers=None):
                try:
                    with opener.open(Request(url+path,data=data,headers=headers or {}),timeout=120) as response:
                        return response.read()
                except HTTPError as exc:
                    detail=json.loads(exc.read()) if path.startswith("/factory/api/") else {}
                    raise RuntimeError(f"{path}: HTTP {exc.code}: {detail.get('error','non_factory_response')}") from exc
            token=re.search(r'name="factory-token" content="([^"]+)"',request("/").decode())[1]
            def api(path,body=None,raw=None):
                data=raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
                return json.loads(request("/factory/api/"+path,data,{"X-Factory":token} if data is not None else {}))
            yield request,api
        finally:
            if proc.poll() is None:
                proc.send_signal(signal.SIGINT)
            try:
                proc.communicate(timeout=20)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.communicate()
                raise
            if proc.returncode!=0:
                # The workspace can contain public articles. Never log document text.
                raise RuntimeError(f"Factory exit {proc.returncode}")


def wait(api,ident,expected):
    deadline=monotonic()+120
    while monotonic()<deadline:
        row=api("jobs/"+ident)
        if row["phase"]==expected:
            return row
        if row["phase"] in ("failed","cancelled","interrupted"):
            raise RuntimeError(f"Factory job {row['phase']}: {row.get('error')}")
        sleep(.05)
    raise TimeoutError("Factory job timeout")


def export_check(request,job,documents):
    raw=request(f"/factory/api/jobs/{job}/bundle")
    with ZipFile(BytesIO(raw)) as archive:
        manifest=json.loads(archive.read("manifest.json"))
        assert len(manifest["documents"])==len(documents)
        for row in manifest["documents"]:
            ident=row["id"]
            expected=documents[ident]
            md=archive.read(ident+".md")
            side=json.loads(archive.read(ident+".json"))
            assert md.decode()==expected["markdown"]
            assert side==expected["sidecar"]
            assert sha256(md).hexdigest()==row["markdown_sha256"]
            assert row["revision"]==expected["document"]["revision"]
    return {"documents":len(documents),"zip_sha256":sha256(raw).hexdigest(),"manifest_and_bytes_match":True}


def ask(request,token,draft,question,expected_source,expected_quote,corpus="fixture"):
    started=monotonic()
    result=json.loads(request("/api/v1/chat",json.dumps({
        "token":token,"corpus":corpus,"q":question}).encode(),
        {"Content-Type":"application/json"}))
    assert result["error"] is None
    turn,=result["turns"]
    assert turn["version_id"]==draft["id"]
    answer=turn["result"]
    matched=(answer["status"]=="no_evidence" and not answer["claims"]) if expected_source is None else (
        answer["status"]=="answered" and any(expected_quote in c["quote"] and c["source"]==expected_source
        for claim in answer["claims"] for c in claim["citations"]))
    return {"status":answer["status"],"seconds":monotonic()-started,
            "model":answer["model"],"expected_witness_matched":matched},turn


def confirm(request,draft,corpus):
    token=re.search(r'name="token" value="([^"]+)"',request("/versions").decode())[1]
    form=urlencode({"token":token,"id":draft["id"],"expected":"","operation":"confirm"}).encode()
    request("/versions",form,{"Content-Type":"application/x-www-form-urlencoded"})
    assert {"corpus_id":corpus,"active_id":draft["id"]} in json.loads(request("/api/v1/active"))["active"]


def article_diagnostic(request,api,folder):
    """Full PDF import + derivative export; no fictitious human review."""
    pins=json.loads((folder/"manifest.json").read_text())
    results=[]
    for n,pin in enumerate(pins,1):
        row={k:pin[k] for k in ("doi","pdf_sha256","pdf_bytes","pages","license","acquisition")}
        if pin["acquisition"]!="verified":
            results.append(row)
            continue
        name=pin["filename"]
        raw=(folder/name).read_bytes()
        assert sha256(raw).hexdigest()==pin["pdf_sha256"] and len(raw)==pin["pdf_bytes"]
        corpus=f"article-{n}"
        api("corpora",{"id":corpus,"label":"Isolated licensed article diagnostic"})
        job=api("jobs",{"corpus":corpus})["id"]
        api(f"jobs/{job}/files?name={name}",raw=raw)
        t=monotonic()
        api(f"jobs/{job}/start",{})
        converted=wait(api,job,"converted")
        ident,=converted["documents"]
        data=api("docs/"+ident)
        doc,side=data["document"],data["sidecar"]
        assert doc["source"]["sha256"]==pin["pdf_sha256"]
        assert request(f"/factory/api/docs/{ident}/original")==raw
        row.update(conversion_seconds=monotonic()-t,conversion_status=doc["status"],
                   blocks=len(side["blocks"]),warnings=side["warnings"],
                   pages_without_text=side.get("pages_without_text",[]),
                   pages_with_blocks=sorted({b["page"] for b in side["blocks"] if b.get("page")}),
                   doi_in_converted_text=pin["doi"] in data["markdown"],
                   derivative_export=export_check(request,job,{ident:data}))
        # Known PDF/abstract numeric quality failures remain unresolved.
        # Explicitly test the existing unapproved-document build guard, not a fake approval.
        try:
            api("build",{"corpus":corpus,"mode":"replace","selection":[ident],"expected":None})
        except RuntimeError as exc:
            code=str(exc).split(": ")[-1]
            assert code in ("document_not_approved","ocr_page_transcription_required"),code
            row.update(build="BLOCKED_PENDING_REVIEW",guard=code,generation="NOT_RUN")
        else:
            raise AssertionError("unapproved article entered build")
        results.append(row)
    return results


def run(e5,gguf,repeats=1,article_dir=None):
    if type(repeats) is not int or not 1<=repeats<=10:
        raise ValueError("repeats must be between 1 and 10")
    verify_sources()
    started=monotonic()
    env=dict(os.environ,HF_HUB_OFFLINE="1",TRANSFORMERS_OFFLINE="1",
             ARVAN_GATEWAY_API_KEY="",LOCAL_RAG_PILOT_PRESSURE="1")
    for key in list(env):
        if key.startswith("LOCAL_RAG_ARVAN_") or key.lower() in ("http_proxy","https_proxy","all_proxy","hf_token","pythonpath"):
            env.pop(key,None)
    with TemporaryDirectory() as temporary:
        root=Path(temporary)
        with session(root,e5,gguf,env) as (request,api):
            state=api("state")
            assert state["generation_configured"] and state["index_configured"] and not state["gemini"] and not state["model_loaded"]
            api("corpora",{"id":"fixture","label":"Public synthetic fixture"})
            job=api("jobs",{"corpus":"fixture"})["id"]
            originals={"mass.txt":TEXT,"garden.txt":GARDEN}
            for name,text in originals.items():
                api(f"jobs/{job}/files?name={name}",raw=text.encode())
            api(f"jobs/{job}/start",{})
            converted=wait(api,job,"converted")
            assert len(converted["documents"])==2 and not api("state")["model_loaded"]
            documents={}
            for ident in converted["documents"]:
                data=api("docs/"+ident)
                doc=data["document"]
                assert request(f"/factory/api/docs/{ident}/original")==originals[doc["source"]["name"]].encode()
                approved=api(f"docs/{ident}/review",{"revision":doc["revision"],"reviewer":"CI fixture",
                    "note":"Synthetic smoke only, not independent review","approve":True})
                assert approved["approved"],approved
                documents[ident]=api("docs/"+ident)
            exported=export_check(request,job,documents)
            t=monotonic()
            index=api("build",{"corpus":"fixture","mode":"replace",
                "selection":converted["documents"],"expected":None})["id"]
            draft=wait(api,index,"staged")["draft"]
            stage_seconds=monotonic()-t
            assert api("state")["model_loaded"]
            confirm(request,draft,"fixture")
            active=[{"corpus_id":"fixture","active_id":draft["id"]}]
            hits={}
            for mode in ("sparse","dense","hybrid"):
                t=monotonic()
                result=api("evidence",{"corpus":"fixture","question":QUESTION,"mode":mode,"top_k":2})
                witness=result["hits"][0]["evidence"]
                assert result["version_id"]==draft["id"] and witness["source"]=="mass.txt"
                assert TEXT in witness["quote"]
                source=next(d for d in documents.values() if d["document"]["source"]["name"]=="mass.txt")
                block=source["sidecar"]["blocks"][witness["line"]-1]
                offset=(block.get("original_range") or block.get("revision_range") or [0])[0]
                assert block["text"][witness["start"]-offset:witness["end"]-offset]==witness["quote"]
                hits[mode]={"first_source":"mass.txt","seconds":monotonic()-t,"exact_quote":True}
            chat_token=re.search(r'name="token" value="([^"]+)"',request("/chat?corpus=fixture").decode())[1]
            turns,receipts=[],[]
            for question,source,quote in ((QUESTION,"mass.txt",TEXT),("zzzznomatch",None,None))*repeats:
                row,turn=ask(request,chat_token,draft,question,source,quote)
                assert row["expected_witness_matched"],row
                turns.append(row);receipts.append(turn)
            novel=[]
            for case,question,source,quote in (
                ("rephrased","وزن نمونه خیالی آذر چقدر است؟","mass.txt",TEXT),
                ("second_document","باغ خیالی چه فصلی شکوفه می‌دهد؟","garden.txt",GARDEN),
                ("unknown","شناسه ناموجود zzzzothermissing",None,None)):
                row,turn=ask(request,chat_token,draft,question,source,quote)
                novel.append({"case":case,**row});receipts.append(turn)
            assert json.loads(request("/api/v1/chat?corpus=fixture"))["turns"]==receipts
            articles=article_diagnostic(request,api,article_dir) if article_dir else []
        # First OS process and workspace lock have exited. Reopen, do not rebuild.
        reopened_at=monotonic()
        with session(root,e5,gguf,env) as (request,api):
            state=api("state")
            assert not state["model_loaded"]
            assert json.loads(request("/api/v1/active"))["active"]==active
            assert api("jobs/"+job)["phase"]=="converted" and api("jobs/"+index)["phase"]=="staged"
            assert json.loads(request("/api/v1/chat?corpus=fixture"))["turns"]==receipts
            for ident,expected in documents.items():
                assert api("docs/"+ident)==expected
                assert request(f"/factory/api/docs/{ident}/original")==originals[expected["document"]["source"]["name"]].encode()
            reopened_export=export_check(request,job,documents)
            sparse=api("evidence",{"corpus":"fixture","question":QUESTION,"mode":"sparse"})
            assert sparse["version_id"]==draft["id"] and TEXT in sparse["hits"][0]["evidence"]["quote"]
            assert not api("state")["model_loaded"],"sparse reopened search loaded E5"
            token=re.search(r'name="token" value="([^"]+)"',request("/chat?corpus=fixture").decode())[1]
            row,turn=ask(request,token,draft,QUESTION,"mass.txt",TEXT)
            assert row["expected_witness_matched"],row
            receipts.append(turn)
            assert json.loads(request("/api/v1/chat?corpus=fixture"))["turns"]==receipts
        return {"fixture_members":draft["members"],"version_id":draft["id"],"retrieval":hits,
            "stage_seconds":stage_seconds,"turns":turns,"history_count":len(receipts),
            "repeats":repeats,"latency":latency_summary(turns),"novel_diagnostic":novel,
            "derivative_export":exported,"reopened_export":reopened_export,"public_full_articles":articles,
            "reopen":{"active_preserved":True,"history_preserved":True,"originals_preserved":True,
                      "sparse_without_e5":True,"answer":row,"seconds":monotonic()-reopened_at},
            "elapsed_seconds":monotonic()-started,"actual_e5_gguf":True,"external_generation":False}


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--e5",type=Path,required=True)
    p.add_argument("--gguf",type=Path,required=True)
    p.add_argument("--receipt",type=Path,required=True)
    p.add_argument("--repeats",type=int,default=1)
    p.add_argument("--article-dir",type=Path)
    a=p.parse_args()
    report=run(a.e5.resolve(),a.gguf.resolve(),a.repeats,a.article_dir)
    a.receipt.write_text(json.dumps(report,ensure_ascii=False,indent=2))
    print(json.dumps(report,ensure_ascii=False))
