"""Q08 bounded full-paper intake pilot: publisher rights/identity and offline Factory.

Discover two non-overlapping volume groups, inspect a fixed bounded sample.
Never approve a PDF, invent a review attestation, build an index or publish
article content. Only public metadata, hashes and aggregate measurements leave
the disposable runner. Completeness here is the publisher's page-range check,
not a human review of content or official Q08 acceptance.
"""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
import resource
from time import monotonic,perf_counter,sleep
from unicodedata import decimal
from urllib.parse import urljoin,urlsplit,unquote
from urllib.request import Request,build_opener,HTTPRedirectHandler
from urllib.error import HTTPError

from conversion_archive import ArchiveLimits
from check_q06_offline_install import prove_isolation

HOST="mj.tbzmed.ac.ir"
BASE="https://"+HOST
LICENSE="https://creativecommons.org/licenses/by/4.0/"
VOLUMES={"A":(44,43),"B":(46,45)}
SAMPLE=10
MAX_CANDIDATES=18
MAX_TOTAL=96*1024**2
LIMITS=ArchiveLimits()


def digest(raw):
    return sha256(raw).hexdigest()


def trusted_url(value,base=BASE):
    absolute=urljoin(base,value)
    u=urlsplit(absolute)
    if (u.scheme!="https" or u.hostname!=HOST or u.username or u.password
            or u.port not in (None,443) or u.query or u.fragment):
        raise ValueError("unexpected_publisher_url")
    return absolute


class SamePublisher(HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        trusted_url(newurl,req.full_url)
        return super().redirect_request(req,fp,code,msg,headers,newurl)


def fetch(url,limit):
    url=trusted_url(url)
    sleep(.4)
    request=Request(url,headers={"User-Agent":"Local-RAG-Q08-bounded-research/1.0"})
    with build_opener(SamePublisher()).open(request,timeout=22) as response:
        trusted_url(response.geturl())
        raw=response.read(limit+1)
    if not raw or len(raw)>limit:
        raise ValueError("publisher_response_size")
    return raw


def reason(exc):
    if isinstance(exc,HTTPError):
        return "HTTP_"+str(exc.code)
    if isinstance(exc,ValueError) and re.fullmatch(r"[a-z_]+",str(exc)):
        return str(exc)
    return type(exc).__name__


def digits(text):
    return "".join(str(decimal(c)) if c.isdecimal() else c for c in text)


def archive_candidates(raw,archive_url):
    from bs4 import BeautifulSoup
    soup=BeautifulSoup(raw,"html.parser")
    result=set()
    for a in soup.find_all("a",href=True):
        try:
            url=trusted_url(a["href"],archive_url)
        except (ValueError,TypeError):
            continue
        match=re.fullmatch(r"/(?:fa/)?Article/(mj-\d+)",urlsplit(url).path,re.I)
        if match:
            result.add(match[1].lower())
    return sorted(result,key=lambda slug:int(slug.split("-")[1]))


def article_metadata(raw,slug,volume,issue):
    from bs4 import BeautifulSoup
    soup=BeautifulSoup(raw,"html.parser")
    url=f"{BASE}/fa/Article/{slug}"
    whole=digits(soup.get_text(" ",strip=True))
    def meta(name):
        return {m.get("content","").strip() for m in soup.find_all("meta",attrs={"name":name}) if m.get("content","").strip()}
    dois=meta("citation_doi")
    if not dois:
        dois={unquote(urlsplit(a["href"]).path.lstrip("/")).lower()
              for a in soup.find_all("a",href=True)
              if urlsplit(a["href"]).hostname in ("doi.org","dx.doi.org")
              and re.fullmatch(r"/10\.34172/mj\.[a-z0-9.]+",urlsplit(a["href"]).path.lower())}
    dois={d.lower().strip() for d in dois}
    if len(dois)!=1 or not re.fullmatch(r"10\.34172/mj\.[a-z0-9.]+",next(iter(dois))):
        raise ValueError("doi_unverified")
    doi=next(iter(dois))
    # Confirm the cited issue and range in publisher text. A PDF link alone
    # or a general journal-level open access statement is not sufficient.
    ranges=set(re.findall(rf"(?<!\d){volume}\s*\(\s*{issue}\s*\)\s*[:：]\s*(\d+)\s*[-–—−]\s*(\d+)",whole))
    if len(ranges)!=1:
        raise ValueError("publisher_page_range_unverified")
    first,last=map(int,next(iter(ranges)))
    if not 3<=last-first+1<=60:
        raise ValueError("publisher_page_range_out_of_scope")
    first_meta,last_meta=meta("citation_firstpage"),meta("citation_lastpage")
    if first_meta and first_meta!={str(first)} or last_meta and last_meta!={str(last)}:
        raise ValueError("publisher_page_range_conflict")
    if doi not in whole.lower():
        raise ValueError("publisher_doi_not_visible")
    # Require exact license path in article-specific document, not a generic
    # assertion of OA. The article page is recorded as license evidence.
    license_links=[]
    for a in soup.find_all("a",href=True):
        u=urlsplit(a["href"])
        if (u.scheme in ("https","http") and u.hostname=="creativecommons.org"
                and u.path.rstrip("/")=="/licenses/by/4.0" and not u.query and not u.fragment):
            license_links.append(a["href"])
    if not license_links and not re.search(r"https?://creativecommons\.org/licenses/by/4\.0(?:/|\b)",whole,re.I):
        raise ValueError("article_license_unverified")
    if not any(h.get_text(" ",strip=True)=="چکیده" for h in soup.find_all(["h2","h3","h4"])):
        raise ValueError("persian_abstract_unverified")
    pdfs=set()
    for href in list(meta("citation_pdf_url"))+[a["href"] for a in soup.find_all("a",href=True)]:
        try:
            target=trusted_url(href,url)
        except (ValueError,TypeError):
            continue
        if re.fullmatch(r"/PDF/[A-Za-z0-9._-]+\.pdf",urlsplit(target).path,re.I):
            pdfs.add(target)
    if len(pdfs)!=1:
        raise ValueError("publisher_pdf_link_unverified")
    return {"doi":doi,"source_url":url,"pdf_url":next(iter(pdfs)),"volume":volume,"issue":issue,
            "first_page":first,"last_page":last,"pages":last-first+1,"license":"CC-BY-4.0",
            "license_url":LICENSE,"publisher_html_sha256":digest(raw)}


def acquire(work):
    import pymupdf
    work.mkdir(parents=True,exist_ok=True)
    papers=work/"papers"
    papers.mkdir(mode=0o700)
    groups={g:[] for g in VOLUMES}
    issues=[]
    seen=set()
    stop=False
    for group,volumes in VOLUMES.items():
        for volume in volumes:
            for issue in range(1,7):
                url=f"{BASE}/fa/Archive/{volume}/{issue}"
                entry={"group":group,"volume":volume,"issue":issue,"url":url}
                if stop:
                    issues.append({**entry,"status":"NOT_RUN_RATE_LIMIT"})
                    continue
                try:
                    html=fetch(url,2*1024**2)
                    ids=archive_candidates(html,url)
                    if not ids:
                        raise ValueError("archive_no_article_links")
                    unique=[]
                    for slug in ids:
                        if slug not in seen:
                            seen.add(slug)
                            groups[group].append((slug,volume,issue))
                            unique.append(slug)
                    entry.update(status="verified_archive_links",sha256=digest(html),
                                 candidate_links=len(ids),new_candidates=len(unique))
                except Exception as exc:
                    entry.update(status="BLOCKED",reason=reason(exc))
                    stop=isinstance(exc,HTTPError) and exc.code in (403,429)
                issues.append(entry)
    inventory={"scope":"article landing-page candidates only; not license-verified or full articles",
               "issues":issues,"groups":{g:[{"slug":s,"volume":v,"issue":i} for s,v,i in rows] for g,rows in groups.items()}}
    (work/"inventory.json").write_text(json.dumps(inventory,indent=2))
    print("Q08_INVENTORY "+json.dumps({g:len(v) for g,v in groups.items()}),flush=True)
    rows=[]
    known_doi=set()
    known_sha=set()
    used=0
    for group,candidates in groups.items():
        accepted=0
        for slug,volume,issue in candidates[:MAX_CANDIDATES]:
            if accepted>=SAMPLE or stop:
                break
            row={"group":group,"slug":slug,"volume":volume,"issue":issue}
            try:
                meta=article_metadata(fetch(f"{BASE}/fa/Article/{slug}",2*1024**2),slug,volume,issue)
                row.update(meta)
                if meta["doi"] in known_doi:
                    raise ValueError("duplicate_doi")
                pdf=fetch(meta["pdf_url"],min(LIMITS.member_bytes,MAX_TOTAL-used))
                pin=digest(pdf)
                if not pdf.startswith(b"%PDF-") or pin in known_sha:
                    raise ValueError("invalid_or_duplicate_pdf")
                with pymupdf.open(stream=pdf,filetype="pdf") as doc:
                    if doc.needs_pass or len(doc)!=meta["pages"]:
                        raise ValueError("pdf_page_count_mismatch")
                    # Language signal is not scientific QC or an assumption of
                    # correct extraction. Count only, do not export raw text.
                    persian_pages=sum(sum("\u0600"<=c<="\u06ff" for c in p.get_text())>=100 for p in doc)
                if persian_pages<max(1,(meta["pages"]+1)//2):
                    raise ValueError("full_text_persian_language_unverified")
                filename=slug+".pdf"
                (papers/filename).write_bytes(pdf)
                known_doi.add(meta["doi"])
                known_sha.add(pin)
                used+=len(pdf)
                accepted+=1
                row.update(filename=filename,sha256=pin,bytes=len(pdf),
                           persian_text_signal_pages=persian_pages,
                           status="publisher_pdf_verified",
                           full_article_attested=False,review_reference=None)
            except Exception as exc:
                row.update(status="BLOCKED",reason=reason(exc))
                stop=isinstance(exc,HTTPError) and exc.code in (403,429)
            rows.append(row)
            print("Q08_ACQUIRE_CASE "+json.dumps(row),flush=True)
    receipt={"scope":"bounded sample; publication page count and license checked; human completeness NOT_REVIEWED",
             "sample_target_each":SAMPLE,"max_candidates_each":MAX_CANDIDATES,
             "candidate_counts":{g:len(v) for g,v in groups.items()},"rows":rows,
             "accepted":{g:sum(x["status"]=="publisher_pdf_verified" and x["group"]==g for x in rows) for g in groups},
             "acquired_bytes":used,"rate_limit_stop":stop}
    (work/"acquisition.json").write_text(json.dumps(receipt,indent=2))
    print("Q08_ACQUISITION_SUMMARY "+json.dumps({k:v for k,v in receipt.items() if k!="rows"}),flush=True)


def batches(rows):
    current=[]
    size=0
    for row in rows:
        if current and (size+row["bytes"]>LIMITS.total_bytes or len(current)>=LIMITS.entries):
            yield current
            current=[]
            size=0
        current.append(row)
        size+=row["bytes"]
    if current:
        yield current


def run(work,host_namespace):
    from factory_jobs import FactoryJobs,PRIVATE_LIMIT,digest as file_sha
    from scientific_conversion import has_unmapped_glyphs
    from factory_preview import PNG
    import pymupdf
    isolation=prove_isolation(host_namespace)
    acquisition=json.loads((work/"acquisition.json").read_text())
    rows=[r for r in acquisition["rows"] if r["status"]=="publisher_pdf_verified"]
    assert len({r["doi"] for r in rows})==len(rows)==len({r["sha256"] for r in rows})
    root=work/"private"
    db=work/"registry.sqlite3"
    def forbidden_loader():
        raise AssertionError("an unreviewed full paper must never load an index model")
    service=FactoryJobs(root,db,e5=work/"unconfigured-model",loader=forbidden_loader)
    results=[]
    jobs=[]
    began=perf_counter()
    try:
        for group in VOLUMES:
            corpus="paper-"+group.lower()
            service.create_corpus(corpus,"Licensed full PDF review queue "+group)
            for batch in batches([r for r in rows if r["group"]==group]):
                t=perf_counter()
                job=service.new_upload(corpus)
                for row in batch:
                    path=work/"papers"/row["filename"]
                    assert path.stat().st_size==row["bytes"] and file_sha(path)==row["sha256"]
                    with pymupdf.open(path) as pdf:
                        assert len(pdf)==row["pages"] and not pdf.needs_pass
                    with path.open("rb") as stream:
                        got=service.upload(job["id"],row["filename"],row["bytes"],stream)
                    assert got["sha256"]==row["sha256"]
                service.start_conversion(job["id"])
                service.worker.join(timeout=45*len(batch)+30)
                assert not service.worker.is_alive()
                final=service.get(job["id"])
                assert final["phase"] in ("converted","failed")
                by_name={}
                for ident in final["documents"]:
                    doc,side,md=service.get_document(ident)
                    by_name[doc["source"]["name"]]=(doc,side,md)
                for row in batch:
                    out={"group":group,"doi":row["doi"],"filename":row["filename"],"sha256":row["sha256"],
                         "original_bytes":row["bytes"],"pages":row["pages"],"scientific_review":"NOT_REVIEWED"}
                    if row["filename"] not in by_name:
                        rejects=[x["reason"] for x in final["rejected"] if x["name"]==row["filename"]]
                        out.update(status="conversion_rejected",reasons=rejects)
                        results.append(out)
                        continue
                    doc,side,md=by_name[row["filename"]]
                    assert doc["source"]["sha256"]==row["sha256"] and not doc["approved"] and doc["revision"]==0
                    assert side["pdf_page_count"]==row["pages"]
                    try:
                        service.build(corpus,"replace",[doc["id"]],None)
                    except ValueError as exc:
                        assert str(exc) in ("document_not_approved","pdf_page_repair_required",
                                            "ocr_page_transcription_required"),str(exc)
                        gate=str(exc)
                    else:
                        raise AssertionError("unapproved PDF staged")
                    counts=Counter(b.get("page") for b in side.get("blocks",[]))
                    risks=Counter(b.get("page") for b in side.get("blocks",[]) if has_unmapped_glyphs(b["text"]))
                    repair=set(side.get("repair_required_pages",[]))
                    missing=set(side.get("pages_without_text",[]))
                    for p in (*counts,*risks,*repair,*missing):
                        if p is not None:
                            assert 1<=p<=row["pages"]
                    queue=[{"page":n,"blocks":counts[n],"unmapped_blocks":risks[n],
                            "repair_required":n in repair,"no_native_text":n in missing,
                            "review":"NOT_REVIEWED"} for n in range(1,row["pages"]+1)]
                    # Render original through production preview, never publish pixels.
                    preview_page=min(repair) if repair else max(1,(row["pages"]+1)//2)
                    png=service.pdf_page_preview(doc["id"],preview_page)
                    assert png.startswith(PNG)
                    side_path=md.with_suffix(".json")
                    out.update(status=doc["status"],warnings=side["warnings"],
                               blocks=doc["blocks"],excluded_parts=len(side.get("excluded_parts",[])),
                               markdown_bytes=md.stat().st_size,sidecar_bytes=side_path.stat().st_size,
                               build_denied=gate,review_queue=queue,preview_page=preview_page,
                               preview_sha256=digest(png),preview_bytes=len(png))
                    results.append(out)
                jobs.append({"group":group,"input_documents":len(batch),"phase":final["phase"],
                             "seconds":perf_counter()-t,"private_bytes_after":service.usage()})
                print("Q08_CONVERSION_BATCH "+json.dumps(jobs[-1]),flush=True)
        assert not db.exists() and service.embedder is None
        before=service.usage()
        snapshot={d["id"]:d["sidecar_sha256"] for d in service.documents()}
        service.close()
        service=FactoryJobs(root,db,e5=work/"unconfigured-model",loader=forbidden_loader)
        assert {d["id"]:d["sidecar_sha256"] for d in service.documents()}==snapshot
        for ident in snapshot:
            doc,side,md=service.get_document(ident)
            assert not doc["approved"]
        assert not db.exists()
        assert service.usage()==before
        derived=[x for x in results if "markdown_bytes" in x]
        originals=sum(x["original_bytes"] for x in results)
        derivatives=sum(x["markdown_bytes"]+x["sidecar_bytes"] for x in derived)
        # Extrapolation is a scenario based on this small sample, not a quota
        # guarantee; indexes, revisions, restore and temp headroom excluded.
        projected=(before*200/len(rows)) if rows else None
        receipt={"scope":"full publisher PDF intake only; no human review, index, retrieval or scientific acceptance",
                 "isolation":isolation,"candidate_counts":acquisition["candidate_counts"],
                 "acquired":acquisition["accepted"],"converted_documents":len(derived),
                 "pages_converted":sum(x["pages"] for x in derived),
                 "unreviewed_pages":sum(len(x["review_queue"]) for x in derived),
                 "gate_denials":sum("build_denied" in x for x in results),
                 "actual_private_bytes":before,"raw_pdf_bytes":originals,"derivative_bytes":derivatives,
                 "private_quota_bytes":PRIVATE_LIMIT,"sample_linear_200_bytes":projected,
                 "sample_linear_200_exceeds_quota":projected>PRIVATE_LIMIT if projected is not None else None,
                 "reopened":True,"index_created":False,"model_loaded":False,
                 "results":results,"batches":jobs,"elapsed_seconds":perf_counter()-began,
                 "peak_parent_rss_kib":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                 "peak_child_rss_kib":resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
                 "new_api_dispatches":0}
        (work/"intake-receipt.json").write_text(json.dumps(receipt,indent=2))
        print("Q08_INTAKE_SUMMARY "+json.dumps({k:v for k,v in receipt.items() if k not in ("results","batches")}),flush=True)
        print("Q08_INTAKE_RECEIPT "+json.dumps(receipt),flush=True)
        if not rows or any(acquisition["accepted"][g]==0 for g in VOLUMES):
            raise SystemExit(2)
    finally:
        service.close()


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("action",choices=("acquire","run"))
    p.add_argument("--work",type=Path,required=True)
    p.add_argument("--host-namespace")
    a=p.parse_args()
    if a.action=="acquire":
        acquire(a.work)
    else:
        run(a.work,a.host_namespace)
