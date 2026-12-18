"""Two disjoint groups of 100 publisher full-PDF candidates for real Factory intake.

This extends the measured 10+10 pilot using its exact pins; new PDFs are not
called reviewed or approved. Article contents, rendered pages and workspace
are ephemeral. Preserve reproducible public metadata and per-page audit
queues, including unsuccessful cases. No embedding, paid API or human
attestation. Stop on publisher access denial/rate limit, not retry around it.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import resource
from shutil import disk_usage
from time import perf_counter,monotonic

from q08_publisher_intake import (BASE,LICENSE,LIMITS,fetch,reason,digest,
                                  article_metadata,archive_candidates,batches)
from check_q06_offline_install import prove_isolation

ROOT=Path(__file__).resolve().parents[1]
PILOT=ROOT/"docs/reports/execution/2026-12-15_Q08_PUBLISHER_FULL_PDF_INTAKE_RECEIPT.json"
VOLUMES={"A":(44,43,42,41,40),"B":(46,45,47,48)}
TARGET=100
BASELINE=ROOT/"docs/reports/execution/2026-12-17_Q08_SCALE_BASELINE.json"
SUPPLEMENT_TARGETS={"A":35,"B":0}
SUPPLEMENT_VOLUMES={"A":(48,47),"B":()}
PIN_FIELDS=("group","doi","filename","sha256","pages")
MANIFEST_FIELDS=("group","doi","filename","sha256","bytes","pages","source_url",
                 "license","license_url","review_reference","full_article_attested")


def supplement_plan():
    """Frozen previous real run; reserve only untouched publisher issues."""
    baseline=json.loads(BASELINE.read_text(encoding="utf-8"))
    assert baseline["schema"]=="q08-scale-baseline.v1" and baseline["run_id"]==49588138161
    rows=baseline["rows"]
    good=[r for r in rows if r["status"]=="publisher_pdf_verified"]
    assert Counter(r["group"] for r in good)=={"A":65,"B":100}
    assert len({r["doi"] for r in good})==len({r["sha256"] for r in good})==len({r["filename"].casefold() for r in good})==165
    assert all(r["full_article_attested"] is False and r["review_reference"] is None for r in good)
    pins=baseline["conversion_pins"]
    assert len(pins)==165 and all(r["scientific_review"]=="NOT_REVIEWED" and r["build_denied"] in
        ("document_not_approved","pdf_page_repair_required","ocr_page_transcription_required") for r in pins)
    ident=lambda r:tuple(r[k] for k in PIN_FIELDS)
    assert {ident(r) for r in good}=={ident(r) for r in pins}
    assert not DEV_DOIS.intersection(r["doi"] for r in good)
    summary=baseline["summary"]
    assert summary["converted"]=={"A":65,"B":100}
    assert summary["pages_converted"]==sum(r["pages"] for r in good)==1762
    assert summary["gate_denials"]==165 and not summary["conversion_rejected"] and not summary["preview_failures"]
    assert summary["reopened"] and not summary["index_created"] and not summary["model_loaded"]
    assert sum(r["bytes"] for r in good)==summary["raw_acquisition_bytes"]
    assert not summary["new_api_dispatches"]
    candidates=baseline["supplement_candidates"]
    assert len(candidates)==90 and len({r["slug"] for r in candidates})==90
    assert not {r["slug"] for r in rows}.intersection(r["slug"] for r in candidates)
    assert not {(r["volume"],r["issue"]) for r in rows}.intersection(
        (r["volume"],r["issue"]) for r in candidates)
    assert all((r["volume"]==48 and 1<=r["issue"]<=5) or
               (r["volume"]==47 and 2<=r["issue"]<=6) for r in candidates)
    candidates=sorted(candidates,key=lambda r:(0 if r["volume"]==48 else 1,r["issue"],int(r["slug"].split("-")[1])))
    return baseline,good,candidates


def cumulative_manifest(previous,current):
    rows=previous+current
    assert len({r["doi"] for r in rows})==len({r["sha256"] for r in rows})==len({r["filename"].casefold() for r in rows})==len(rows)
    assert not DEV_DOIS.intersection(r["doi"] for r in rows)
    assert all(r["review_reference"] is None and r["full_article_attested"] is False for r in rows)
    counts=Counter(r["group"] for r in rows)
    assert set(counts)<={"A","B"} and all(counts[g]<=TARGET for g in counts)
    return [{k:r[k] for k in MANIFEST_FIELDS} for r in rows]
CANDIDATE_LIMIT=220
MAX_RAW=640*1024**2
QUOTA_MIB=1024
ACQUIRE_SECONDS=25*60
TRANSPORT_FAILURE_LIMIT=2
CONVERT_SECONDS=32*60
BATCH_DOCUMENTS=12
DEV_DOIS={"10.34172/mj.026.35318","10.34172/mj.2023.017"}


def atomic_json(path,value):
    temp=path.with_suffix(".tmp")
    temp.write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding="utf-8")
    temp.replace(path)


def prior_pins():
    rows=json.loads(PILOT.read_text())["acquisition"]
    assert len(rows)==20 and len({r["sha256"] for r in rows})==20
    assert len({r["doi"] for r in rows})==20
    assert not DEV_DOIS.intersection(r["doi"] for r in rows)
    for group in VOLUMES:
        assert sum(r["group"]==group for r in rows)==10
        assert all(r["volume"] in VOLUMES[group] for r in rows if r["group"]==group)
    return {r["slug"]:r for r in rows}


def acquire(work,supplement=False):
    import pymupdf
    from urllib.error import HTTPError, URLError
    work.mkdir(parents=True,exist_ok=True)
    papers=work/"papers"
    papers.mkdir(mode=0o700)
    volumes=SUPPLEMENT_VOLUMES if supplement else VOLUMES
    targets=SUPPLEMENT_TARGETS if supplement else {g:TARGET for g in VOLUMES}
    baseline,previous,candidates=supplement_plan() if supplement else (None,[],[])
    assert set(volumes["A"]).isdisjoint(volumes["B"])
    pins={} if supplement else prior_pins()
    deadline=monotonic()+ACQUIRE_SECONDS
    rows=[]
    issues=[]
    groups={g:[] for g in VOLUMES}
    counts=Counter()
    used=0
    known_doi={r["doi"] for r in baseline["rows"] if "doi" in r} if supplement else set()
    known_sha={r["sha256"] for r in previous}
    known_names={r["filename"].casefold() for r in previous}
    stop=None
    consecutive_transport_failures=0

    def transport_outcome(exc=None):
        nonlocal stop,consecutive_transport_failures
        if isinstance(exc,HTTPError) and exc.code in (403,429):
            stop="publisher_HTTP_"+str(exc.code)
            return
        transient=(isinstance(exc,HTTPError) and 500<=exc.code<=599
                   or isinstance(exc,(TimeoutError,ConnectionError))
                   or isinstance(exc,URLError) and not isinstance(exc,HTTPError))
        consecutive_transport_failures=consecutive_transport_failures+1 if transient else 0
        if consecutive_transport_failures>=TRANSPORT_FAILURE_LIMIT:
            stop="publisher_transport_unavailable"

    def stop_reason():
        if monotonic()>deadline:
            return "acquisition_time_budget"
        if used>=MAX_RAW:
            return "raw_byte_budget"
        if disk_usage(work).free<128*1024**2+LIMITS.member_bytes:
            return "acquisition_disk_headroom"
        return None

    def save():
        receipt={"schema":"q08-publisher-scale-acquisition.v1",
                 "target_each":None if supplement else TARGET,"target_counts":targets,"volumes":volumes,
                 "baseline_run":baseline["run_id"] if supplement else None,
                 "candidate_limit_each":CANDIDATE_LIMIT,
                 "candidate_counts":{g:len(v) for g,v in groups.items()},
                 "accepted":{g:counts[g] for g in VOLUMES},
                 "prior_pilot_pins_verified":sum(r.get("prior_pilot_pin_verified") is True
                                                for r in rows if r["status"]=="publisher_pdf_verified"),
                 "new_distinct_pdfs":sum(r.get("prior_pilot_pin_verified") is False
                                         for r in rows if r["status"]=="publisher_pdf_verified"),
                 "acquired_bytes":used,"raw_byte_limit":MAX_RAW,
                 "stop_reason":stop,"scientific_review":"NOT_REVIEWED",
                 "consecutive_transport_failures":consecutive_transport_failures,
                 "transport_failure_limit":TRANSPORT_FAILURE_LIMIT,
                 "rows":rows}
        atomic_json(work/"acquisition.json",receipt)
        return receipt

    def handle(group,slug,volume,issue):
        nonlocal stop,used
        stop=stop or stop_reason()
        if stop:
            return
        row={"group":group,"slug":slug,"volume":volume,"issue":issue}
        stage="article_metadata"
        try:
            meta=article_metadata(fetch(f"{BASE}/fa/Article/{slug}",2*1024**2),slug,volume,issue)
            row.update(meta)
            if meta["doi"] in DEV_DOIS:
                raise ValueError("excluded_prior_qa_dev_article")
            if meta["doi"] in known_doi:
                raise ValueError("duplicate_doi")
            old=pins.get(slug)
            if old and (old["group"]!=group or any(meta[k]!=old[k] for k in
                    ("doi","pdf_url","source_url","pages","license","license_url","volume","issue"))):
                raise ValueError("prior_pilot_identity_changed")
            limit=min(LIMITS.member_bytes,MAX_RAW-used)
            if limit<1:
                raise ValueError("raw_byte_budget")
            stage="pdf_download"
            pdf=fetch(meta["pdf_url"],limit)
            stage="pdf_validation"
            pin=digest(pdf)
            if old and (pin!=old["sha256"] or len(pdf)!=old["bytes"]):
                raise ValueError("prior_pilot_bytes_changed")
            if not pdf.startswith(b"%PDF-") or pin in known_sha:
                raise ValueError("invalid_or_duplicate_pdf")
            with pymupdf.open(stream=pdf,filetype="pdf") as doc:
                if doc.needs_pass or len(doc)!=meta["pages"]:
                    raise ValueError("pdf_page_count_mismatch")
                persian_pages=sum(sum("\u0600"<=c<="\u06ff" for c in p.get_text())>=100 for p in doc)
            if persian_pages<max(1,(meta["pages"]+1)//2):
                raise ValueError("full_text_persian_language_unverified")
            filename=slug+".pdf"
            if filename.casefold() in known_names:
                raise ValueError("duplicate_filename")
            with (papers/filename).open("xb") as stream:
                stream.write(pdf)
            known_doi.add(meta["doi"])
            known_sha.add(pin)
            known_names.add(filename.casefold())
            used+=len(pdf)
            counts[group]+=1
            row.update(filename=filename,sha256=pin,bytes=len(pdf),
                       persian_text_signal_pages=persian_pages,
                       status="publisher_pdf_verified",prior_pilot_pin_verified=old is not None,
                       full_article_attested=False,review_reference=None)
            transport_outcome()
        except Exception as exc:
            row.update(status="BLOCKED",reason=reason(exc),failure_stage=stage)
            transport_outcome(exc)
        rows.append(row)
        save()
        print("Q08_SCALE_ACQUIRE_CASE "+json.dumps(row),flush=True)

    # Inventory all fixed issue pages first, without querying any unknown host.
    # An article link is only a candidate, not an accepted full paper.
    if supplement:
        # Use the verified archive inventory from the earlier immutable artifact.
        groups["A"]=[(r["slug"],r["volume"],r["issue"]) for r in candidates]
    for group,group_volumes in ({} if supplement else volumes).items():
        seen=set()
        for volume in group_volumes:
            for issue in range(1,7):
                stop=stop or stop_reason()
                if stop:
                    break
                url=f"{BASE}/fa/Archive/{volume}/{issue}"
                entry={"group":group,"volume":volume,"issue":issue,"url":url}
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
                    transport_outcome()
                except Exception as exc:
                    entry.update(status="BLOCKED",reason=reason(exc))
                    transport_outcome(exc)
                issues.append(entry)
            if stop:
                break
        if stop:
            break
    inventory={"scope":"candidate links only","volumes":volumes,"issues":issues,
               "baseline_run":baseline["run_id"] if supplement else None,
               "groups":{g:[{"slug":s,"volume":v,"issue":i} for s,v,i in rows_g]
                         for g,rows_g in groups.items()}}
    atomic_json(work/"inventory.json",inventory)
    print("Q08_SCALE_INVENTORY "+json.dumps({g:len(v) for g,v in groups.items()}),flush=True)
    # First reverify the old sample's exact identity and bytes, count separately.
    for group in VOLUMES:
        for slug,old in pins.items():
            if old["group"]==group:
                handle(group,slug,old["volume"],old["issue"])
    # Alternate the groups so a bounded acquisition does not exhaust one
    # group's entire time budget before attempting the other. No Test tuning.
    iterators={g:iter([x for x in groups[g] if x[0] not in pins][:CANDIDATE_LIMIT]) for g in VOLUMES}
    exhausted=set()
    while not stop and any(counts[g]<targets[g] and g not in exhausted for g in VOLUMES):
        for group in VOLUMES:
            if stop or counts[group]>=targets[group] or group in exhausted:
                continue
            try:
                slug,volume,issue=next(iterators[group])
            except StopIteration:
                exhausted.add(group)
                continue
            handle(group,slug,volume,issue)
    if not stop and any(counts[g]<targets[g] for g in VOLUMES):
        stop="eligible_candidates_exhausted"
    receipt=save()
    print("Q08_SCALE_ACQUISITION "+json.dumps({k:v for k,v in receipt.items() if k!="rows"}),flush=True)


def bounded_batches(rows):
    for batch in batches(rows):
        for start in range(0,len(batch),BATCH_DOCUMENTS):
            yield batch[start:start+BATCH_DOCUMENTS]


def run(work,host_namespace,supplement=False,alternate=False):
    import pymupdf
    from factory_jobs import FactoryJobs,digest as file_sha
    from factory_storage import quota_bytes,PRIVATE_LIMIT
    from factory_preview import PNG
    from scientific_conversion import has_unmapped_glyphs
    import sys
    sys.path.insert(0,str(ROOT/"packaging"))
    from q08_corpus_preflight import preflight
    isolation=prove_isolation(host_namespace)
    acquisition=json.loads((work/"acquisition.json").read_text())
    rows=[r for r in acquisition["rows"] if r["status"]=="publisher_pdf_verified"]
    assert len(rows)==len({r["doi"] for r in rows})==len({r["sha256"] for r in rows})==len({r["filename"].casefold() for r in rows})
    assert not DEV_DOIS.intersection(r["doi"] for r in rows)
    assert all(r["full_article_attested"] is False and r["review_reference"] is None for r in rows)
    volumes=SUPPLEMENT_VOLUMES if supplement else VOLUMES
    targets=SUPPLEMENT_TARGETS if supplement else {g:TARGET for g in VOLUMES}
    assert acquisition.get("target_counts")==targets
    assert not alternate or supplement
    if not alternate:
        assert all(r["volume"] in volumes[r["group"]] for r in rows)
    assert all(sum(r["group"]==g for r in rows)<=targets[g] for g in VOLUMES)
    if supplement:
        baseline,previous,candidates=supplement_plan()
        assert acquisition["baseline_run"]==baseline["run_id"]
        if alternate:
            from q08_alternate_publisher import validate_rows
            validate_rows(acquisition,rows,baseline,previous)
        else:
            available={(r["slug"],r["volume"],r["issue"]) for r in candidates}
            assert all((r["slug"],r["volume"],r["issue"]) in available for r in rows)
        atomic_json(work/"cumulative-review-manifest-unattested.json",cumulative_manifest(previous,rows))
    # Exact official manifest shape, with honest missing review. Verify that
    # even 200 complete publisher PDFs cannot bypass the human review gate.
    manifest=[{k:r[k] for k in MANIFEST_FIELDS} for r in rows]
    atomic_json(work/"review-manifest-unattested.json",manifest)
    try:
        preflight(manifest,work/"papers")
    except ValueError as exc:
        expected="article_review_missing" if len(rows)==2*TARGET else "requires_two_complete_groups"
        assert str(exc)==expected,str(exc)
        preflight_denial=str(exc)
    else:
        raise AssertionError("unattested Q08 manifest unexpectedly accepted")
    root=work/"private"
    db=work/"registry.sqlite3"

    def forbidden_loader():
        raise AssertionError("unreviewed PDFs must not load a model")

    service=FactoryJobs(root,db,e5=work/"unconfigured-model",loader=forbidden_loader,
                        private_limit=quota_bytes(QUOTA_MIB))
    results=[]
    jobs=[]
    began=perf_counter()
    stop=None
    reopened=False
    def save():
        derived=[x for x in results if "markdown_bytes" in x]
        state=service.storage_status()
        assert not db.exists() and service.embedder is None
        summary={"schema":"q08-publisher-scale-intake.v1",
                 "scope":"full publisher PDF intake only; scientific review, indexing and acceptance NOT_RUN",
                 "isolation":isolation,"candidate_counts":acquisition["candidate_counts"],"target_counts":targets,
                 "baseline_run":baseline["run_id"] if supplement else None,
                 "acquired":acquisition["accepted"],
                 "prior_pilot_pins_verified":acquisition["prior_pilot_pins_verified"],
                 "new_distinct_pdfs":acquisition["new_distinct_pdfs"],
                 "converted":{g:sum(x["group"]==g for x in derived) for g in VOLUMES},
                 "converted_documents":len(derived),
                 "pages_converted":sum(x["pages"] for x in derived),
                 "repair_documents":sum(x["build_denied"]=="pdf_page_repair_required" for x in derived),
                 "repair_pages":sum(sum(p["repair_required"] for p in x["review_queue"]) for x in derived),
                 "unreviewed_pages":sum(len(x["review_queue"]) for x in derived),
                 "gate_denials":sum("build_denied" in x for x in derived),
                 "conversion_rejected":sum(x["status"]=="conversion_rejected" for x in results),
                 "preview_failures":sum(x.get("preview_status")=="BLOCKED" for x in derived),
                 "actual_private_bytes":state["used_bytes"],
                 "private_quota_bytes":state["limit_bytes"],
                 "default_quota_bytes":PRIVATE_LIMIT,
                 "raw_acquisition_bytes":acquisition["acquired_bytes"],
                 "converted_derivative_bytes":sum(x["markdown_bytes"]+x["sidecar_bytes"] for x in derived),
                 "storage":state,"review_manifest_preflight_denial":preflight_denial,
                 "reopened":reopened,"index_created":False,"model_loaded":False,
                 "stop_reason":stop,"elapsed_seconds":perf_counter()-began,
                 "peak_parent_rss_kib":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                 "peak_child_rss_kib":resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
                 "new_api_dispatches":0}
        atomic_json(work/"scale-intake-receipt.json",{**summary,"results":results,"batches":jobs})
        return summary

    try:
        for group in VOLUMES:
            service.create_corpus("paper-"+group.lower(),"Full PDF review queue "+group)
        # Interleave the bounded upload batches, retain both groups in one workspace.
        iterators={g:iter(bounded_batches([r for r in rows if r["group"]==g])) for g in VOLUMES}
        exhausted=set()
        while len(exhausted)<len(VOLUMES) and not stop:
            for group in VOLUMES:
                if group in exhausted or stop:
                    continue
                try:
                    batch=next(iterators[group])
                except StopIteration:
                    exhausted.add(group)
                    continue
                remaining=CONVERT_SECONDS-(perf_counter()-began)
                if remaining<45*len(batch)+30:
                    stop="conversion_time_budget"
                    break
                corpus="paper-"+group.lower()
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
                    out={"group":group,"doi":row["doi"],"filename":row["filename"],
                         "sha256":row["sha256"],"original_bytes":row["bytes"],
                         "pages":row["pages"],"scientific_review":"NOT_REVIEWED"}
                    if row["filename"] not in by_name:
                        rejects=[x["reason"] for x in final["rejected"] if x["name"]==row["filename"]]
                        out.update(status="conversion_rejected",reasons=rejects)
                    else:
                        doc,side,md=by_name[row["filename"]]
                        assert doc["source"]["sha256"]==row["sha256"] and not doc["approved"] and doc["revision"]==0
                        assert side["pdf_page_count"]==row["pages"]
                        assert file_sha(md)==side["markdown_sha256"]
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
                        excluded=Counter(b.get("page") for b in side.get("excluded_parts",[]))
                        assert all(p is None or 1<=p<=row["pages"] for p in (*counts,*risks,*repair,*missing,*excluded))
                        queue=[{"page":n,"blocks":counts[n],"unmapped_blocks":risks[n],
                                "excluded_blocks":excluded[n],"repair_required":n in repair,
                                "no_native_text":n in missing,"review":"NOT_REVIEWED"} for n in range(1,row["pages"]+1)]
                        preview_page=min(repair) if repair else max(1,(row["pages"]+1)//2)
                        out.update(status=doc["status"],warnings=side["warnings"],
                                   blocks=doc["blocks"],excluded_parts=sum(excluded.values()),
                                   markdown_bytes=md.stat().st_size,sidecar_bytes=md.with_suffix(".json").stat().st_size,
                                   sidecar_sha256=doc["sidecar_sha256"],markdown_sha256=side["markdown_sha256"],
                                   build_denied=gate,review_queue=queue,preview_page=preview_page)
                        try:
                            png=service.pdf_page_preview(doc["id"],preview_page)
                            assert png.startswith(PNG)
                            out.update(preview_status="rendered_not_reviewed",preview_sha256=digest(png),preview_bytes=len(png))
                        except (ValueError,OSError) as exc:
                            out.update(preview_status="BLOCKED",preview_error=reason(exc))
                    results.append(out)
                    print("Q08_SCALE_CONVERT_CASE "+json.dumps(out),flush=True)
                jobs.append({"group":group,"input_documents":len(batch),"phase":final["phase"],
                             "seconds":perf_counter()-t,"private_bytes_after":service.usage()})
                summary=save()
                print("Q08_SCALE_BATCH "+json.dumps(jobs[-1]),flush=True)
                print("Q08_SCALE_PROGRESS "+json.dumps({k:summary[k] for k in
                      ("converted","converted_documents","pages_converted","actual_private_bytes","gate_denials","elapsed_seconds")}),flush=True)
        before=service.usage()
        snapshot={d["id"]:d["sidecar_sha256"] for d in service.documents()}
        service.close()
        service=FactoryJobs(root,db,e5=work/"unconfigured-model",loader=forbidden_loader,
                            private_limit=quota_bytes(QUOTA_MIB))
        assert {d["id"]:d["sidecar_sha256"] for d in service.documents()}==snapshot
        for ident in snapshot:
            doc,side,md=service.get_document(ident)
            assert not doc["approved"] and file_sha(md)==side["markdown_sha256"]
            assert file_sha(root/doc["stored"])==doc["source"]["sha256"]
        assert service.usage()==before
        reopened=True
        summary=save()
        print("Q08_SCALE_INTAKE "+json.dumps(summary),flush=True)
        if supplement:
            historical=baseline["summary"]
            cumulative={"scope":"historical intake plus additional intake in separate disposable workspaces; NOT simultaneous 200, review or index",
                        "baseline_run":baseline["run_id"],
                        "converted":{g:historical["converted"][g]+summary["converted"][g] for g in VOLUMES},
                        "pages_converted":historical["pages_converted"]+summary["pages_converted"],
                        "gate_denials":historical["gate_denials"]+summary["gate_denials"],
                        "new_api_dispatches":0,"scientific_review":"NOT_REVIEWED","index_created":False}
            atomic_json(work/"cumulative-intake-metrics.json",cumulative)
            print("Q08_SCALE_SUPPLEMENT_CUMULATIVE "+json.dumps(cumulative),flush=True)
        # Passing means intake target, not scientific acceptance.
        if (any(summary["converted"][g]!=targets[g] for g in VOLUMES)
                or summary["gate_denials"]!=sum(targets.values()) or summary["preview_failures"]
                or not reopened):
            raise SystemExit(2)
    finally:
        service.close()


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("action",choices=("acquire","run"))
    p.add_argument("--work",type=Path,required=True)
    p.add_argument("--host-namespace")
    p.add_argument("--supplement",action="store_true")
    a=p.parse_args()
    if a.action=="acquire":
        acquire(a.work,a.supplement)
    else:
        run(a.work,a.host_namespace,a.supplement)
