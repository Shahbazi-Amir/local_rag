"""Two fixed public articles: page-risk audit and separately scoped abstract QA.

Full PDF never approved by this diagnostic. Only a byte-verified, explicitly
attributed normalized publisher abstract enters an ephemeral QA corpus.
Receipts contain statistics, hashes and case IDs, never source text or answers.
"""
import argparse
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic
from unicodedata import decimal
from zipfile import ZipFile

ROOT=Path(__file__).resolve().parents[1]
PINS=ROOT/"docs/reports/execution/2026-12-15_Q02_TEXT_FLAGS_RECEIPT.json"
QRELS=ROOT/"tests/q02-q04-publisher-cases.json"


def digest(raw):
    return sha256(raw).hexdigest()


def canonical(text):
    # Preserve decimal/ratio notation; only digit script and ZWNJ are normalized.
    return " ".join("".join(str(decimal(c)) if c.isdecimal() else c for c in text)
                    .replace("\u200c"," ").split())


def fact_matches(text,case):
    if case["source"] is None:
        return False
    value=canonical(text)
    # Whole numeric lexeme; avoid 0/46 matching 10/46 or 0/460.
    nums=re.findall(r"(?<![\d.,/٫٬])\d+(?:[.,/٫٬]\d+)*(?![\d.,/٫٬])",value)
    return case["number"] in nums and canonical(case["anchor"]) in value


def split_reference(reference):
    # Only insert paragraph breaks at existing sentence boundaries.
    # No number normalization or new article content.
    parts=re.split(r"(?<=\.)\s+(?=[^\d])",reference)
    if " ".join(parts)!=reference or any(not p for p in parts):
        raise ValueError("abstract_segmentation_loss")
    return parts


def page_audit(path,pin):
    import pymupdf
    from pypdf import PdfReader
    from document_conversion import convert_document
    from factory_corrections import number_sequence
    from scientific_conversion import has_unmapped_glyphs

    raw=path.read_bytes()
    if digest(raw)!=pin["pdf_sha256"] or len(raw)!=pin["pdf_bytes"]:
        raise ValueError("pinned_pdf_changed")
    started=monotonic()
    _,side=convert_document(path,{"name":path.name,"sha256":digest(raw)})
    reader=PdfReader(path)
    rows=[]
    with pymupdf.open(path) as pdf:
        assert len(pdf)==len(reader.pages)==pin["pages"] and not pdf.needs_pass
        for index,page in enumerate(pdf,1):
            blocks=[b for b in side["blocks"] if b.get("page")==index]
            excluded=[b for b in side.get("excluded_parts",[]) if b.get("page")==index]
            risky=[b for b in blocks if has_unmapped_glyphs(b["text"])]
            native=number_sequence(page.get_text(sort=False))
            independent=number_sequence(reader.pages[index-1].extract_text() or "")
            boxed=[b for b in blocks if b.get("bbox")]
            for b in boxed:
                x0,y0,x1,y1=b["bbox"]
                assert page.rect.x0-2<=x0<x1<=page.rect.x1+2
                assert page.rect.y0-2<=y0<y1<=page.rect.y1+2
            regions=[]
            for b in [*risky,*excluded]:
                regions.append({"part":b["part"],"bbox":b.get("bbox"),
                    "reason":b.get("reason","unmapped_glyph"),"text_sha256":digest(b["text"].encode())})
            rows.append({"page":index,"blocks":len(blocks),"boxes":len(boxed),
                "tables":sum(b["type"]=="table" for b in blocks),
                "table_rows":sum(len(b.get("rows",[])) for b in blocks if b["type"]=="table"),
                "formulas":sum(b["type"]=="formula" for b in blocks),
                "unmapped_blocks":len(risky),"excluded_parts":len(excluded),
                "native_numeric_tokens":len(native),"pypdf_numeric_tokens":len(independent),
                "matching_numeric_multiset":sum((Counter(native)&Counter(independent)).values()),
                "numeric_sequences_equal":native==independent,"regions":regions})
    return {"pdf_sha256":digest(raw),"status":side["status"],"warnings":side["warnings"],
            "pages":rows,"elapsed_seconds":monotonic()-started,
            "interpretation":"disagreement is review triage, not proof either extractor is correct"}


def prepare(work):
    from acquire_q08_diagnostic_articles import acquire
    from q02_public_pdf_benchmark import fetch,abstract_from_html
    from bs4 import BeautifulSoup
    folder=work/"articles"
    acquire(folder)
    downloads=json.loads((folder/"manifest.json").read_text())
    source_pins=json.loads(PINS.read_text())["articles"]
    cases=json.loads(QRELS.read_text())
    manifests=[]
    for n,(row,pin) in enumerate(zip(downloads,source_pins,strict=True),1):
        assert row["doi"]==pin["doi"]
        out={**row,"source":n,"publisher_html":pin["html"],"reference_sha256":pin["reference_sha256"]}
        if row["acquisition"]=="verified":
            out["full_pdf_audit"]=page_audit(folder/row["filename"],pin)
        try:
            html=fetch(pin["html"],2*1024**2)
            reference=abstract_from_html(html,doi=pin["doi"])
            if digest(reference.encode())!=pin["reference_sha256"]:
                raise ValueError("publisher_reference_changed")
            soup=BeautifulSoup(html,"html.parser")
            titles=soup.find_all("h1")
            if len(titles)!=1:
                raise ValueError("publisher_title_boundary_unverified")
            title=titles[0].get_text(" ",strip=True)
            parts=split_reference(reference)
            # Fixed qrels must have a witness in the independently fetched reference.
            # Do not silently drop a case that disagrees with source.
            checks={c["id"]:any(fact_matches(part,c) for part in parts)
                    for c in cases if c["source"]==n}
            if not all(checks.values()):
                out["reference_case_checks"]=checks
                raise ValueError("qrel_reference_mismatch")
            metadata=f"# {title}\n\nDOI: {pin['doi']}\n\nPublisher: {pin['html']}\n\nLicense: CC BY 4.0; normalized abstract only, not full PDF.\n\n"
            md=metadata+"\n\n".join(parts)+"\n"
            name=f"publisher-{n}-abstract.md"
            (folder/name).write_bytes(md.encode())
            (folder/f"publisher-{n}.html").write_bytes(html)
            out.update(abstract_status="verified",html_sha256=digest(html),
                       abstract_file=name,abstract_md_sha256=digest(md.encode()),
                       abstract_parts=len(parts),reference_case_checks=checks)
        except Exception as exc:
            out["abstract_status"]="BLOCKED_"+(str(exc) if isinstance(exc,ValueError) and re.fullmatch(r"[a-z_]+",str(exc)) else type(exc).__name__)
        manifests.append(out)
    result={"scope":"26-page PDF review inventory; normalized publisher abstracts only for QA",
            "qrels_sha256":digest(QRELS.read_bytes()),"articles":manifests}
    (folder/"review-manifest.json").write_text(json.dumps(result,ensure_ascii=False,indent=2))
    print("PUBLISHER_PREPARE "+json.dumps(result,ensure_ascii=False),flush=True)


def citation_exact(c,documents):
    data=documents.get(c["source"])
    if data is None or c["sha256"]!=data["document"]["source"]["sha256"]:
        return False
    line=c["line"]
    blocks=data["sidecar"]["blocks"]
    if type(line) is not int or not 1<=line<=len(blocks):
        return False
    block=blocks[line-1]
    if c["part"]!=block["part"] or c["part_bbox"] is not None:
        return False
    offset=(block.get("original_range") or [0])[0]
    lo,hi=c["start"]-offset,c["end"]-offset
    return 0<=lo<hi<=len(block["text"]) and block["text"][lo:hi]==c["quote"]


def evaluate(work,source):
    sys.path.insert(0,str(source))
    sys.path.insert(0,str(source/"packaging"))
    from smoke_factory_local import session,wait,confirm,export_check
    from smoke_core import verify_sources
    verify_sources()
    folder=work/"articles"
    manifest=json.loads((folder/"review-manifest.json").read_text())
    cases=json.loads(QRELS.read_text())
    assert digest(QRELS.read_bytes())==manifest["qrels_sha256"]
    report={"scope":"separate normalized publisher abstracts, fixed DEV diagnostic; no complete-PDF or independent human acceptance",
            "qrels_sha256":manifest["qrels_sha256"],"articles":manifest["articles"],"new_api_dispatches":0}
    if not all(p["abstract_status"]=="verified" for p in manifest["articles"]):
        report["status"]="BLOCKED_REFERENCE"
    else:
        env=dict(os.environ,HF_HUB_OFFLINE="1",TRANSFORMERS_OFFLINE="1",ARVAN_GATEWAY_API_KEY="",LOCAL_RAG_PILOT_PRESSURE="1")
        for key in list(env):
            if key.startswith("LOCAL_RAG_ARVAN_") or key.lower() in ("http_proxy","https_proxy","all_proxy","hf_token","pythonpath"):
                env.pop(key,None)
        models=json.loads((source/"packaging/model-manifest.json").read_text())["models"]
        e5=work/"model"/models["e5"]["revision"]
        gguf=work/"qwen"/models["qwen"]["filename"]
        with TemporaryDirectory() as temp:
            root=Path(temp)
            with session(root,e5,gguf,env) as (request,api):
                corpus="publisher-abstracts"
                api("corpora",{"id":corpus,"label":"Publisher abstracts only — diagnostic"})
                job=api("jobs",{"corpus":corpus})["id"]
                for pin in manifest["articles"]:
                    raw=(folder/pin["abstract_file"]).read_bytes()
                    assert digest(raw)==pin["abstract_md_sha256"]
                    assert digest((folder/f"publisher-{pin['source']}.html").read_bytes())==pin["html_sha256"]
                    api(f"jobs/{job}/files?name={pin['abstract_file']}",raw=raw)
                api(f"jobs/{job}/start",{})
                converted=wait(api,job,"converted")
                documents={}
                by_id={}
                for ident in converted["documents"]:
                    data=api("docs/"+ident)
                    doc=data["document"]
                    name=doc["source"]["name"]
                    raw=(folder/name).read_bytes()
                    assert data["markdown"].encode()==raw and request(f"/factory/api/docs/{ident}/original")==raw
                    assert doc["status"]=="converted" and not data["sidecar"]["warnings"]
                    # Mechanical verification of the direct-MD excerpt only.
                    # Never represent this as review of a PDF or human adjudication.
                    api(f"docs/{ident}/review",{"revision":doc["revision"],"reviewer":"CI byte verification",
                        "note":"Publisher abstract only: pinned normalized reference, exact Markdown bytes; not human review or complete article","approve":True})
                    data=api("docs/"+ident)
                    documents[name]=data
                    by_id[ident]=data
                assert len(documents)==2
                exported=export_check(request,job,by_id)
                assert not api("state")["model_loaded"]
                t=monotonic()
                index=api("build",{"corpus":corpus,"mode":"replace","selection":converted["documents"],"expected":None})["id"]
                draft=wait(api,index,"staged")["draft"]
                stage=monotonic()-t
                confirm(request,draft,corpus)
                token=re.search(r'name="token" value="([^"]+)"',request("/chat?corpus="+corpus).decode())[1]
                results=[]
                turns=[]
                for c in cases:
                    name=f"publisher-{c['source']}-abstract.md"
                    retrieval={}
                    for mode in ("sparse","dense","hybrid"):
                        found=api("evidence",{"corpus":corpus,"question":c["question"],"mode":mode,"top_k":5})
                        assert found["version_id"]==draft["id"]
                        hits=[h["evidence"] for h in found["hits"]]
                        assert all(citation_exact(x,documents) for x in hits)
                        ranks=[i for i,x in enumerate(hits,1) if x["source"]==name and fact_matches(x["quote"],c)]
                        retrieval[mode]={"hits":len(hits),"witness_rank":min(ranks) if ranks else None}
                    t=monotonic()
                    response=json.loads(request("/api/v1/chat",json.dumps({"token":token,"corpus":corpus,"q":c["question"]}).encode(),{"Content-Type":"application/json"}))
                    assert response["error"] is None
                    turn,=response["turns"]
                    turns.append(turn)
                    assert turn["version_id"]==draft["id"]
                    answer=turn["result"]
                    citations=[x for claim in answer["claims"] for x in claim["citations"]]
                    exact=all(citation_exact(x,documents) for x in citations)
                    assert exact
                    assert all(claim["text"] in [x["quote"] for x in claim["citations"]] for claim in answer["claims"])
                    supported=any(x["source"]==name and fact_matches(x["quote"],c) for x in citations)
                    matched=(answer["status"]=="no_evidence" and not citations) if c["source"] is None else answer["status"]=="answered" and supported
                    results.append({"case":c["id"],"expected_answer":c["source"] is not None,
                        "status":answer["status"],"witness_anchor_number_match":supported,
                        "case_match":matched,"citation_exact":exact,"citation_count":len(citations),
                        "seconds":monotonic()-t,"retrieval":retrieval})
                assert json.loads(request("/api/v1/chat?corpus="+corpus))["turns"]==turns
                report.update(status="MEASURED",model=answer["model"],version_id=draft["id"],members=draft["members"],
                    stage_seconds=stage,export=exported,cases=results,
                    case_matches=sum(x["case_match"] for x in results),
                    false_answers=sum(not x["expected_answer"] and x["status"]=="answered" for x in results),
                    false_abstentions=sum(x["expected_answer"] and x["status"]=="no_evidence" for x in results),
                    wrong_witness=sum(x["expected_answer"] and x["status"]=="answered" and not x["case_match"] for x in results))
            # Reopen actual process and verify preserved state without additional inference.
            with session(root,e5,gguf,env) as (request,api):
                assert json.loads(request("/api/v1/chat?corpus="+corpus))["turns"]==turns
                assert {"corpus_id":corpus,"active_id":draft["id"]} in json.loads(request("/api/v1/active"))["active"]
                report["cold_reopen_history"]=True
    (work/"publisher-review.json").write_text(json.dumps(report,ensure_ascii=False,indent=2))
    print("PUBLISHER_REVIEW "+json.dumps(report,ensure_ascii=False),flush=True)


def run(work,host_namespace):
    from check_q06_full_offline import prove_isolation,digest as file_digest
    isolation=prove_isolation(host_namespace)
    venv=work/"fresh"
    assert not venv.exists()
    env=dict(os.environ,HF_HUB_OFFLINE="1",TRANSFORMERS_OFFLINE="1",ARVAN_GATEWAY_API_KEY="")
    subprocess.run([sys.executable,"-m","venv",str(venv)],check=True,env=env,timeout=60)
    py=str(venv/"bin/python")
    subprocess.run([py,"-m","pip","--disable-pip-version-check","install","--no-index","--no-deps","--require-hashes",
        "--find-links",str(work/"wheels"),"-r",str(work/"full-wheel-lock.txt")],check=True,env=env,timeout=240)
    subprocess.run([py,"-m","pip","check"],check=True,env=env,timeout=30)
    bundle=work/"publisher-source.zip"
    subprocess.run([py,"-B",str(ROOT/"packaging/build_core.py"),"--output",str(bundle)],check=True,env=env,timeout=30)
    source=work/"source"
    assert not source.exists()
    with ZipFile(bundle) as archive:
        archive.extractall(source)
    subprocess.run([py,"-B",str(Path(__file__).resolve()),"evaluate","--work",str(work),"--source",str(source)],
        check=True,env=env,cwd=source,timeout=300)
    report=json.loads((work/"publisher-review.json").read_text())
    report["isolation"]=isolation
    report["bundle_sha256"]=file_digest(bundle)
    (work/"publisher-review.json").write_text(json.dumps(report,ensure_ascii=False,indent=2))
    print("PUBLISHER_FINAL "+json.dumps(report,ensure_ascii=False),flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("action",choices=("prepare","evaluate","run"))
    p.add_argument("--work",type=Path,required=True)
    p.add_argument("--source",type=Path)
    p.add_argument("--host-namespace")
    args=p.parse_args()
    if args.action=="prepare":
        prepare(args.work)
    elif args.action=="evaluate":
        evaluate(args.work,args.source)
    else:
        run(args.work,args.host_namespace)
