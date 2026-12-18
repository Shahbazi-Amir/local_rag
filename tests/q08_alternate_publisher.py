"""Bounded alternate source for the outstanding 35 Q08 articles only.

Ghalib Medical Journal is independent of the historical Tabriz publisher.
Only publisher-linked Persian PDFs with article-level CC BY 4.0, DOI, exact
issue/printed page range and actual PDF page count qualify. No automatic review.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
from shutil import disk_usage
from time import monotonic, sleep
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from lxml import html
import pymupdf
import q08_publisher_scale as scale
from q08_publisher_intake import digest, reason, digits, LIMITS, LICENSE

HOSTS={"mj.ghalib.edu.af","www.mj.ghalib.edu.af"}
BASE="https://www.mj.ghalib.edu.af/index.php/mj"
# Publisher archive (observed 2026-12-17); no guessed issue URLs or enumeration.
ISSUES=((1,1,2),(1,2,3),(2,1,4),(2,2,5),(3,1,6),(3,2,8))
SOURCE="ghalib-medical-journal"
TARGET=35
MAX_CANDIDATES=90
MAX_BYTES=scale.MAX_RAW
META_MAX=2*1024**2
DOI_PATTERN=r"10\.58342/(?:ghalibmj|mj)\.v\.(\d+)\.i\.(\d+)\.\d+"
VIEW_PATTERN=r"/index\.php/mj(?:/(?:fa|en))?/article/view/(\d+)"
GALLEY_PATTERN=r"/index\.php/mj(?:/(?:fa|en))?/article/(view|download)/(\d+)/(\d+)(?:/(\d+))?"
ISSUE_PATTERN=r"/index\.php/mj(?:/(?:fa|en))?/issue/view/(\d+)"


def require(ok, code):
    if not ok:
        raise ValueError(code)


def trusted_url(value, base=BASE):
    absolute=urljoin(base,value)
    u=urlsplit(absolute)
    require(u.scheme=="https" and u.hostname in HOSTS and not u.username
            and not u.password and u.port in (None,443) and not u.query and not u.fragment,
            "unexpected_alternate_publisher_url")
    require(any(re.fullmatch(p,u.path) for p in (VIEW_PATTERN,GALLEY_PATTERN,ISSUE_PATTERN)),
            "unexpected_alternate_publisher_path")
    return absolute


def match_url(value, pattern, base=BASE):
    url=trusted_url(value,base)
    m=re.fullmatch(pattern,urlsplit(url).path)
    require(m is not None,"unexpected_alternate_publisher_path")
    return url,m


class SamePublisher(HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        trusted_url(newurl,req.full_url)
        # A redirect may canonicalize the host/locale, but not silently change the article.
        old=urlsplit(req.full_url).path
        new=urlsplit(urljoin(req.full_url,newurl)).path
        canonical=lambda p:re.sub(r"/(?:fa|en)/(?=(?:article|issue)/)","/",p)
        before=re.fullmatch(GALLEY_PATTERN,old)
        after=re.fullmatch(GALLEY_PATTERN,new)
        same_galley=(before and after and (before[2],before[3])==(after[2],after[3])
                     and (not before[4] or before[4]==after[4]))
        require(canonical(old)==canonical(new) or same_galley,"alternate_redirect_changed_identity")
        return super().redirect_request(req,fp,code,msg,headers,newurl)


def fetch(url,limit):
    url=trusted_url(url)
    sleep(.4)
    request=Request(url,headers={"User-Agent":"Local-RAG-Q08-bounded-research/1.0"})
    with build_opener(SamePublisher()).open(request,timeout=22) as response:
        trusted_url(response.geturl())
        raw=response.read(limit+1)
    require(raw and len(raw)<=limit,"publisher_response_size")
    return raw


def class_xpath(name):
    return "contains(concat(' ',normalize-space(@class),' '),' "+name+" ')"


def content(node):
    return " ".join(node.text_content().split())


def page_range(value):
    m=re.fullmatch(r"\s*(\d+)\s*[-–—−]\s*(\d+)\s*",digits(value))
    require(m is not None,"publisher_page_range_unverified")
    first,last=map(int,m.groups())
    require(first>=1 and 3<=last-first+1<=60,"publisher_page_range_out_of_scope")
    return first,last


def doi_of(value,volume,issue):
    value=value.strip().lower().removeprefix("https://doi.org/")
    m=re.fullmatch(DOI_PATTERN,value)
    require(m is not None and (int(m[1]),int(m[2]))==(volume,issue),"publisher_doi_unverified")
    return value


def issue_candidates(raw,volume,issue,issue_id):
    """Parse only individual article summary cards with complete page span."""
    tree=html.fromstring(raw,parser=html.HTMLParser(encoding="utf-8"))
    result=[]; rejected=Counter()
    cards=tree.xpath("//*["+class_xpath("obj_article_summary")+"]")
    for card in cards:
        try:
            links=[]
            for a in card.xpath(".//a[@href]"):
                href=a.get("href")
                try:
                    url,m=match_url(href,VIEW_PATTERN,BASE+"/issue/view/"+str(issue_id))
                    links.append((url,m[1]))
                except ValueError:
                    pass
            ids={v for _,v in links}
            require(len(ids)==1,"article_link_unverified")
            ident=next(iter(ids))
            pages={content(p) for p in card.xpath(".//*["+class_xpath("pages")+"]")}
            require(len(pages)==1,"publisher_page_range_unverified")
            first,last=page_range(next(iter(pages)))
            dois={a.get("href") for a in card.xpath(".//a[@href]")
                  if a.get("href","").lower().startswith("https://doi.org/10.58342/")}
            require(len(dois)==1,"publisher_doi_unverified")
            doi=doi_of(next(iter(dois)),volume,issue)
            # PDF language may be unspecified in older issues; actual Persian
            # extracted-text signal remains mandatory, as in the original path.
            pdfs=[]
            for a in card.xpath(".//a[@href]"):
                label=content(a).casefold()
                if not re.match(r"^pdf(?:\s*\(فارسی\)|\s*\(persian\))?$",label):
                    continue
                try:
                    url,m=match_url(a.get("href"),GALLEY_PATTERN,BASE+"/issue/view/"+str(issue_id))
                    if m[2]==ident:
                        pdfs.append((url,m[3]))
                except ValueError:
                    pass
            require(len({g for _,g in pdfs})==1,"publisher_pdf_link_unverified")
            result.append({"group":"A","publisher":SOURCE,"article_id":ident,
                           "slug":"ghalib-mj-"+ident,"volume":volume,"issue":issue,
                           "issue_id":issue_id,"doi":doi,"first_page":first,"last_page":last,
                           "pages":last-first+1,"source_url":BASE+"/article/view/"+ident,
                           "galley_id":pdfs[0][1]})
        except (ValueError,TypeError) as exc:
            # Candidate screening, not conversion; no text or author data is logged.
            rejected[reason(exc)]+=1
    return result,len(cards),dict(rejected)


def article_metadata(raw,candidate):
    tree=html.fromstring(raw,parser=html.HTMLParser(encoding="utf-8"))
    def meta(name):
        return {v.strip() for v in tree.xpath("//meta[@name=$n]/@content",n=name) if v.strip()}
    dois=meta("citation_doi")
    if not dois:
        # DOI in OJS's dedicated DOI item (not references to other articles).
        dois={a.get("href") for a in tree.xpath("//*["+class_xpath("doi")+"]//a[@href]")}
    require(len(dois)==1 and doi_of(next(iter(dois)),candidate["volume"],candidate["issue"])
            ==candidate["doi"],"publisher_doi_changed")
    # Range independently declared by the issue; require matching article
    # metadata when present, or an exact full/abbreviated citation range.
    expected=(candidate["first_page"],candidate["last_page"])
    first,last=meta("citation_firstpage"),meta("citation_lastpage")
    require(not first or first=={str(expected[0])},"publisher_page_range_conflict")
    require(not last or last=={str(expected[1])},"publisher_page_range_conflict")
    if not first or not last:
        cites=tree.xpath("//*["+class_xpath("citation_display")+"]")
        ranges=[]
        for c in cites:
            ranges.extend(re.findall(r"(?<!\d)(\d+)\s*[-–—−]\s*(\d+)(?!\d)",digits(content(c))))
        def expand(a,b):
            return int(str(a)[:len(str(a))-len(b)]+b) if len(b)<len(str(a)) else int(b)
        require(any((int(a),expand(a,b))==expected for a,b in ranges),"article_page_range_unverified")
    for key,expect in (("citation_volume",candidate["volume"]),("citation_issue",candidate["issue"])):
        vals=meta(key)
        require(not vals or vals=={str(expect)},"publisher_issue_conflict")
    license_links=[]
    for node in tree.xpath("//*["+class_xpath("copyright")+"]|//*["+class_xpath("license")+"]"):
        for a in node.xpath(".//a[@href]"):
            u=urlsplit(a.get("href"))
            if (u.scheme in ("https","http") and u.hostname=="creativecommons.org"
                    and u.path.rstrip("/")=="/licenses/by/4.0" and not u.query and not u.fragment):
                license_links.append(a.get("href"))
    require(license_links,"article_license_unverified")
    # Only the published PDF galley that belongs to this exact DOI's article.
    matches=[]
    for url in meta("citation_pdf_url"):
        u,m=match_url(url,GALLEY_PATTERN,candidate["source_url"])
        if m[2]==candidate["article_id"] and m[3]==candidate["galley_id"]:
            matches.append((u,m))
    for node in tree.xpath("//*["+class_xpath("galleys_links")+"]|//*["+class_xpath("galleys")+"]"):
        for a in node.xpath(".//a[@href]"):
            if not re.match(r"^pdf(?:\s*\(فارسی\)|\s*\(persian\))?$",content(a).casefold()):
                continue
            try:
                u,m=match_url(a.get("href"),GALLEY_PATTERN,candidate["source_url"])
                if m[2]==candidate["article_id"] and m[3]==candidate["galley_id"]:
                    matches.append((u,m))
            except ValueError:
                pass
    require(matches,"publisher_pdf_link_unverified")
    # Prefer the exact citation download URL; if only a viewer is linked,
    # fetch that viewer and accept its own same-article download link.
    matches.sort(key=lambda item:(item[1][1]!="download",item[0]))
    return {**candidate,"pdf_url":matches[0][0],"license":"CC-BY-4.0","license_url":LICENSE,
            "publisher_html_sha256":digest(raw)}


def pdf_bytes(row,limit):
    url=row["pdf_url"]
    raw=fetch(url,limit)
    if raw.startswith(b"%PDF-"):
        return raw,url
    require(len(raw)<=META_MAX,"publisher_pdf_unverified")
    tree=html.fromstring(raw,parser=html.HTMLParser(encoding="utf-8"))
    urls=set()
    for target in tree.xpath("//a[@href]/@href|//iframe[@src]/@src|//embed[@src]/@src"):
        try:
            u,m=match_url(target,GALLEY_PATTERN,url)
            if m[1]=="download" and m[2]==row["article_id"] and m[3]==row["galley_id"]:
                urls.add(u)
        except ValueError:
            pass
    require(len(urls)==1,"publisher_pdf_download_unverified")
    target=next(iter(urls))
    raw=fetch(target,limit)
    require(raw.startswith(b"%PDF-"),"publisher_pdf_unverified")
    return raw,target


def validate_rows(acquisition,rows,baseline,previous):
    require(acquisition.get("publisher")==SOURCE and acquisition.get("target_counts")=={"A":TARGET,"B":0}
            and acquisition.get("baseline_run")==baseline["run_id"],"alternate_scope_mismatch")
    require(len(rows)<=TARGET and acquisition["accepted"]=={"A":len(rows),"B":0},"alternate_count_mismatch")
    known={r["doi"] for r in baseline["rows"] if "doi" in r}
    known_sha={r["sha256"] for r in previous}
    known_name={r["filename"].casefold() for r in previous}
    seen_ids=set()
    for r in rows:
        require(r["group"]=="A" and r["publisher"]==SOURCE
                and (r["volume"],r["issue"],r["issue_id"]) in ISSUES,"alternate_scope_mismatch")
        require(r["article_id"].isdigit() and r["article_id"] not in seen_ids
                and r["filename"]=="ghalib-mj-"+r["article_id"]+".pdf","alternate_identity_mismatch")
        seen_ids.add(r["article_id"])
        require(doi_of(r["doi"],r["volume"],r["issue"])==r["doi"]
                and r["doi"] not in known and r["sha256"] not in known_sha
                and r["filename"].casefold() not in known_name,"alternate_duplicate")
        known.add(r["doi"]); known_sha.add(r["sha256"]); known_name.add(r["filename"].casefold())
        require(re.fullmatch(r"[a-f0-9]{64}",r["sha256"]) is not None
                and re.fullmatch(r"[a-f0-9]{64}",r["publisher_html_sha256"]) is not None,
                "alternate_hash_unverified")
        require(r["license"]=="CC-BY-4.0" and r["license_url"]==LICENSE
                and r["review_reference"] is None and r["full_article_attested"] is False,
                "alternate_license_or_attestation_mismatch")
        require(r["source_url"]==BASE+"/article/view/"+r["article_id"],"alternate_identity_mismatch")
        _,m=match_url(r["pdf_url"],GALLEY_PATTERN)
        require(m[2]==r["article_id"] and m[3]==r["galley_id"],"alternate_identity_mismatch")
        require(page_range(f'{r["first_page"]}-{r["last_page"]}')==(r["first_page"],r["last_page"])
                and r["pages"]==r["last_page"]-r["first_page"]+1
                and r["persian_text_signal_pages"]>=max(1,(r["pages"]+1)//2)
                and 0<r["bytes"]<=LIMITS.member_bytes,"alternate_pdf_metadata_mismatch")


def acquire(work):
    baseline,previous,_=scale.supplement_plan()
    work.mkdir(parents=True,exist_ok=True)
    papers=work/"papers"
    papers.mkdir(mode=0o700)
    deadline=monotonic()+scale.ACQUIRE_SECONDS
    rows=[]; inventory=[]; candidates=[]; used=0; accepted=0
    known={r["doi"] for r in baseline["rows"] if "doi" in r}
    known_sha={r["sha256"] for r in previous}
    known_names={r["filename"].casefold() for r in previous}
    stop=None; failures=0
    def outcome(exc=None):
        nonlocal stop,failures
        if isinstance(exc,HTTPError) and exc.code in (403,429):
            stop="publisher_HTTP_"+str(exc.code); return
        transient=(isinstance(exc,HTTPError) and 500<=exc.code<=599
                   or isinstance(exc,(TimeoutError,ConnectionError))
                   or isinstance(exc,URLError) and not isinstance(exc,HTTPError))
        failures=failures+1 if transient else 0
        if failures>=scale.TRANSPORT_FAILURE_LIMIT:
            stop="publisher_transport_unavailable"
    def budget():
        return ("acquisition_time_budget" if monotonic()>deadline else
                "raw_byte_budget" if used>=MAX_BYTES else
                "acquisition_disk_headroom" if disk_usage(work).free<128*1024**2+LIMITS.member_bytes else None)
    def save():
        result={"schema":"q08-publisher-scale-acquisition.v1","publisher":SOURCE,
                "baseline_run":baseline["run_id"],"target_counts":{"A":TARGET,"B":0},
                "candidate_counts":{"A":len(candidates),"B":0},"accepted":{"A":accepted,"B":0},
                "prior_pilot_pins_verified":0,"new_distinct_pdfs":accepted,
                "acquired_bytes":used,"stop_reason":stop,"scientific_review":"NOT_REVIEWED",
                "consecutive_transport_failures":failures,"rows":rows}
        scale.atomic_json(work/"acquisition.json",result)
        return result
    for volume,issue,issue_id in ISSUES:
        stop=stop or budget()
        if stop: break
        url=BASE+"/issue/view/"+str(issue_id)
        entry={"volume":volume,"issue":issue,"issue_id":issue_id,"url":url}
        try:
            raw=fetch(url,META_MAX)
            found,card_count,rejected=issue_candidates(raw,volume,issue,issue_id)
            seen={c["article_id"] for c in candidates}
            candidates.extend(c for c in found if c["article_id"] not in seen)
            entry.update(status="verified_inventory",cards=card_count,eligible_candidates=len(found),rejected_reasons=rejected,sha256=digest(raw))
            outcome()
        except Exception as exc:
            entry.update(status="BLOCKED",reason=reason(exc)); outcome(exc)
        inventory.append(entry)
        scale.atomic_json(work/"inventory.json",{"publisher":SOURCE,"issues":inventory,"candidates":candidates})
    for candidate in candidates[:MAX_CANDIDATES]:
        stop=stop or budget()
        if stop or accepted>=TARGET: break
        row=dict(candidate); stage="article_metadata"
        try:
            require(row["doi"] not in known and row["doi"] not in scale.DEV_DOIS,"duplicate_doi")
            row=article_metadata(fetch(row["source_url"],META_MAX),row)
            stage="pdf_download"
            raw,url=pdf_bytes(row,min(LIMITS.member_bytes,MAX_BYTES-used))
            stage="pdf_validation"
            pin=digest(raw)
            filename=row["slug"]+".pdf"
            require(pin not in known_sha and filename.casefold() not in known_names,"duplicate_pdf")
            with pymupdf.open(stream=raw,filetype="pdf") as doc:
                require(doc.is_pdf and not doc.needs_pass and len(doc)==row["pages"],"pdf_page_count_mismatch")
                persian=sum(sum("\u0600"<=ch<="\u06ff" for ch in p.get_text())>=100 for p in doc)
            require(persian>=max(1,(row["pages"]+1)//2),"full_text_persian_language_unverified")
            require(len(raw)<=min(LIMITS.member_bytes,MAX_BYTES-used),"raw_byte_budget")
            with (papers/filename).open("xb") as stream: stream.write(raw)
            known.add(row["doi"]); known_sha.add(pin); known_names.add(filename.casefold())
            accepted+=1; used+=len(raw)
            row.update(status="publisher_pdf_verified",pdf_url=url,filename=filename,sha256=pin,bytes=len(raw),
                       persian_text_signal_pages=persian,full_article_attested=False,review_reference=None)
            outcome()
        except Exception as exc:
            row.update(status="BLOCKED",reason=reason(exc),failure_stage=stage); outcome(exc)
        rows.append(row); save()
        print("Q08_SCALE_ACQUIRE_CASE "+json.dumps(row),flush=True)
    if accepted<TARGET and not stop: stop="eligible_candidates_exhausted"
    result=save()
    validate_rows(result,[r for r in rows if r["status"]=="publisher_pdf_verified"],baseline,previous)
    print("Q08_SCALE_ACQUISITION "+json.dumps({k:v for k,v in result.items() if k!="rows"}),flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("action",choices=("acquire","run"))
    p.add_argument("--work",type=Path,required=True)
    p.add_argument("--host-namespace")
    a=p.parse_args()
    if a.action=="acquire":
        acquire(a.work)
    else:
        scale.run(a.work,a.host_namespace,supplement=True,alternate=True)
