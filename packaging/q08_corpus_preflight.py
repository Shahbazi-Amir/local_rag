"""Read-only preflight for two disjoint licensed full-paper PDF groups.
Claims of completeness and rights must be supplied by a reviewer; this tool
checks identity, bytes and structure, not the truth of those attestations.
No download, public corpus upload, or automatic gate acceptance.
"""
import argparse
from hashlib import file_digest
import json
from pathlib import Path
import re
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
import sys
sys.path.insert(0,str(ROOT))
from conversion_archive import ArchiveLimits

LICENSE_URLS={"CC-BY-4.0":"https://creativecommons.org/licenses/by/4.0",
              "CC-BY-SA-4.0":"https://creativecommons.org/licenses/by-sa/4.0",
              "CC0-1.0":"https://creativecommons.org/publicdomain/zero/1.0"}
LICENSES=set(LICENSE_URLS)
FIELDS={"group","doi","filename","sha256","bytes","pages","source_url",
        "license","license_url","review_reference","full_article_attested"}


def https(value):
    if not isinstance(value,str):
        return False
    p=urlsplit(value)
    return p.scheme=="https" and bool(p.hostname) and not p.username and not p.password


def preflight(rows, folder, *, per_group=100):
    import pymupdf
    if type(per_group) is not int or not 1<=per_group<=100:
        raise ValueError("invalid_group_size")
    if not isinstance(rows,list) or len(rows)!=2*per_group:
        raise ValueError("requires_two_complete_groups")
    folder=folder.resolve()
    limits=ArchiveLimits()
    seen={key:set() for key in ("doi","filename","sha256")}
    summary={g:{"articles":0,"bytes":0,"pages":0,"batches":[]} for g in ("A","B")}
    for row in rows:
        if not isinstance(row,dict) or set(row)!=FIELDS or row["group"] not in summary:
            raise ValueError("invalid_article_record")
        if row["full_article_attested"] is not True or not isinstance(row["review_reference"],str) or not row["review_reference"].strip():
            raise ValueError("article_review_missing")
        if (row["license"] not in LICENSES or not all(https(row[k]) for k in ("source_url","license_url"))
                or row["license_url"].rstrip("/")!=LICENSE_URLS[row["license"]]):
            raise ValueError("license_or_source_not_eligible")
        doi=row["doi"].strip().lower() if isinstance(row["doi"],str) else ""
        name=row["filename"]
        pin=row["sha256"]
        if not re.fullmatch(r"10\.\d{4,9}/\S+",doi) or not isinstance(name,str) or not re.fullmatch(r"[a-zA-Z0-9._-]+\.pdf",name) or not isinstance(pin,str) or not re.fullmatch(r"[a-f0-9]{64}",pin):
            raise ValueError("invalid_article_identity")
        for key,value in (("doi",doi),("filename",name.casefold()),("sha256",pin)):
            if value in seen[key]:
                raise ValueError("duplicate_article_identity")
            seen[key].add(value)
        if type(row["bytes"]) is not int or not 0<row["bytes"]<=limits.member_bytes or type(row["pages"]) is not int or row["pages"]<1:
            raise ValueError("invalid_article_size")
        path=folder/name
        if path.is_symlink() or not path.is_file() or path.stat().st_size!=row["bytes"]:
            raise ValueError("article_missing_or_size_mismatch")
        with path.open("rb") as stream:
            if file_digest(stream,"sha256").hexdigest()!=pin:
                raise ValueError("article_sha_mismatch")
        with pymupdf.open(path) as pdf:
            if not pdf.is_pdf or pdf.needs_pass or pdf.page_count!=row["pages"]:
                raise ValueError("article_pdf_structure_mismatch")
        group=summary[row["group"]]
        group["articles"]+=1
        group["bytes"]+=row["bytes"]
        group["pages"]+=row["pages"]
        batches=group["batches"]
        # Direct Factory batch byte/count limits, not ZIP compression estimates.
        if not batches or batches[-1]["bytes"]+row["bytes"]>limits.total_bytes or batches[-1]["count"]>=limits.entries:
            batches.append({"bytes":0,"count":0})
        batches[-1]["bytes"]+=row["bytes"]
        batches[-1]["count"]+=1
    if any(v["articles"]!=per_group for v in summary.values()):
        raise ValueError("unbalanced_groups")
    return {"schema":"q08-corpus-preflight.v1","groups":summary,
            "doi_filename_sha_disjoint":True,"pdf_bytes_and_pages_verified":True,
            "rights_and_full_text":"attested_not_independently_verified",
            "ingestion":"NOT_RUN","scientific_acceptance":False}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--manifest",type=Path,required=True)
    p.add_argument("--folder",type=Path,required=True)
    a=p.parse_args()
    print(json.dumps(preflight(json.loads(a.manifest.read_text()),a.folder),indent=2))


if __name__=="__main__":
    main()
