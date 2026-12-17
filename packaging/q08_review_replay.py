"""Recover selected, previously converted Q08 originals into a fresh review workspace.

No automatic approval, index, inference or external API. A pinned cache can be
used entirely offline; publisher re-acquisition is an explicit separate action.
Run from the repository checkout (publisher helpers are in tests/).
"""
import argparse
from collections import Counter
from functools import partial
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
from conversion_archive import ArchiveLimits
from factory_jobs import FactoryJobs, write_json
from factory_storage import quota_bytes

BASELINE = ROOT / "docs/reports/execution/2026-12-17_Q08_SCALE_BASELINE.json"
BASELINE_SHA = "59d29c6113123766ccb44eee7d5a14ceff3ddb1c933ca73bfefb7cad67b75c7f"
LIMITS = ArchiveLimits()
MAX_SELECTION = 12
PIN_FIELDS = ("group", "doi", "filename", "sha256", "pages")
QUEUE_FIELDS = ["page", "blocks", "unmapped_blocks", "excluded_blocks",
                "repair_required", "no_native_text"]
DENIALS = {"document_not_approved", "pdf_page_repair_required",
           "ocr_page_transcription_required"}


def require(condition, code):
    if not condition:
        raise ValueError(code)


def digest(raw):
    return sha256(raw).hexdigest()


def hex_pin(value):
    return isinstance(value, str) and re.fullmatch(r"[a-f0-9]{64}", value) is not None


def publisher_url(value, pattern):
    require(isinstance(value, str), "invalid_publisher_url")
    url = urlsplit(value)
    require(url.scheme == "https" and url.netloc == "mj.tbzmed.ac.ir"
            and not url.query and not url.fragment and re.fullmatch(pattern, url.path),
            "invalid_publisher_url")


def catalog(data):
    """Match original metadata, conversion receipt and per-page review queue."""
    require(data["schema"] == "q08-scale-baseline.v1"
            and data["review_queue_fields"] == QUEUE_FIELDS, "invalid_receipt_schema")
    rows = [r for r in data["rows"] if r["status"] == "publisher_pdf_verified"]
    pins = data["conversion_pins"]
    queues = data["review_queues"]
    require(len(rows) == len(pins) == len(queues) > 0, "receipt_count_mismatch")
    for field in ("doi", "filename", "sha256"):
        require(len({r[field].casefold() for r in rows}) == len(rows), "duplicate_article")
    for items in (pins, queues):
        require(len({r["sha256"] for r in items}) == len(items), "duplicate_receipt_pin")
    pmap, qmap = ({r["sha256"]: r for r in items} for items in (pins, queues))
    result = {}
    for row in rows:
        key = row["sha256"]
        require(key in pmap and key in qmap, "missing_receipt_pin")
        pin, queue = pmap[key], qmap[key]["pages"]
        require(all(row[k] == pin[k] for k in PIN_FIELDS), "conversion_pin_mismatch")
        require(row["group"] in ("A", "B") and hex_pin(key)
                and isinstance(row["doi"], str)
                and re.fullmatch(r"10\.34172/mj\.[a-z0-9.]+", row["doi"])
                and re.fullmatch(r"mj-\d+", row["slug"])
                and row["filename"] == row["slug"] + ".pdf"
                and type(row["bytes"]) is int and 0 < row["bytes"] <= LIMITS.member_bytes
                and type(row["pages"]) is int and 3 <= row["pages"] <= 60
                and row["pages"] == row["last_page"] - row["first_page"] + 1,
                "invalid_article_pin")
        publisher_url(row["source_url"], r"/fa/Article/" + row["slug"])
        publisher_url(row["pdf_url"], r"/PDF/[A-Za-z0-9._-]+\.pdf")
        require(row["license"] == "CC-BY-4.0"
                and row["license_url"] == "https://creativecommons.org/licenses/by/4.0/"
                and row["full_article_attested"] is False and row["review_reference"] is None
                and pin["scientific_review"] == "NOT_REVIEWED"
                and pin["build_denied"] in DENIALS
                and hex_pin(pin["markdown_sha256"]) and hex_pin(pin["sidecar_sha256"]),
                "invalid_unreviewed_pin")
        require(len(queue) == row["pages"], "review_queue_page_mismatch")
        for page, vals in enumerate(queue, 1):
            require(isinstance(vals, list) and len(vals) == len(QUEUE_FIELDS)
                    and type(vals[0]) is int and vals[0] == page
                    and all(type(n) is int and n >= 0 for n in vals[1:4])
                    and all(type(n) is bool for n in vals[4:]), "invalid_review_queue")
        result[row["doi"]] = {"original": row, "conversion": pin, "queue": queue}
    return result


def frozen_catalog():
    raw = BASELINE.read_bytes()
    require(digest(raw) == BASELINE_SHA, "baseline_digest_mismatch")
    data = json.loads(raw)
    items = catalog(data)
    require(data["run_id"] == 49588138161
            and Counter(x["original"]["group"] for x in items.values()) == {"A": 65, "B": 100},
            "baseline_scope_mismatch")
    return items


def select(items, dois):
    require(0 < len(dois) <= MAX_SELECTION and len(set(dois)) == len(dois),
            "select_one_to_twelve_distinct_dois")
    require(all(d in items for d in dois), "unknown_pinned_doi")
    return [items[d] for d in dois]


def plan(selected):
    return [{"group": r["original"]["group"], "doi": r["original"]["doi"],
             "filename": r["original"]["filename"], "sha256": r["original"]["sha256"],
             "pages": r["original"]["pages"],
             "repair_pages": [p[0] for p in r["queue"] if p[4]],
             "no_native_text_pages": [p[0] for p in r["queue"] if p[5]],
             "all_pages": "NOT_REVIEWED"} for r in selected]


def verify_pdf(raw, row):
    import pymupdf
    require(len(raw) == row["bytes"] and digest(raw) == row["sha256"]
            and raw.startswith(b"%PDF-"), "original_pin_mismatch")
    with pymupdf.open(stream=raw, filetype="pdf") as pdf:
        require(pdf.is_pdf and not pdf.needs_pass and pdf.page_count == row["pages"],
                "original_pdf_structure_mismatch")


def cached_pdf(folder, row):
    path = folder / row["filename"]
    require(not path.is_symlink() and path.is_file()
            and path.stat().st_size == row["bytes"], "cached_pdf_missing_or_changed")
    with path.open("rb") as stream:
        raw = stream.read(row["bytes"] + 1)
    verify_pdf(raw, row)
    return raw


def acquire(selected, papers, *, fetch=None, metadata=None):
    """Explicit network scope: revalidate article identity/rights, pin bytes.
    A failed or rate-limited request stops the selection; no automatic retry.
    Already-cached exact bytes are reused (historic rights evidence only).
    """
    if fetch is None or metadata is None:
        from q08_publisher_intake import fetch as publisher_fetch, article_metadata
        fetch = fetch or publisher_fetch
        metadata = metadata or article_metadata
    require(not papers.is_symlink(), "invalid_cache")
    papers.mkdir(mode=0o700, parents=True, exist_ok=True)
    results = []
    for item in selected:
        row = item["original"]
        target = papers / row["filename"]
        if target.exists() or target.is_symlink():
            cached_pdf(papers, row)
            results.append({"doi": row["doi"], "status": "cached_exact"})
            continue
        html = fetch(row["source_url"], 2 * 1024**2)
        current = metadata(html, row["slug"], row["volume"], row["issue"])
        fields = ("doi", "source_url", "pdf_url", "volume", "issue", "first_page",
                  "last_page", "pages", "license", "license_url")
        require(all(current[k] == row[k] for k in fields), "publisher_metadata_changed")
        raw = fetch(row["pdf_url"], row["bytes"])
        verify_pdf(raw, row)
        # Exclusive publication, never replace pre-existing cache data.
        with target.open("xb") as stream:
            stream.write(raw)
        results.append({"doi": row["doi"], "status": "reacquired_exact",
                        "publisher_html_pin_match": current["publisher_html_sha256"] ==
                        row["publisher_html_sha256"]})
    return results


def stage(selected, papers, workspace, *, quota_mib=256):
    """Enter the same private Factory as owner_pilot, leaving every PDF unapproved."""
    from owner_pilot import own_workspace
    from light_runtime import SESSION, configure_threads
    configure_threads()
    os.environ["LOCAL_RAG_PILOT_PRESSURE"] = "1"
    work = partial(SESSION.work, wait=False)
    require(not papers.is_symlink() and papers.is_dir(), "invalid_cache")
    private_limit = quota_bytes(quota_mib)
    # Verify the complete selected set before creating the destination.
    for item in selected:
        cached_pdf(papers, item["original"])
    require(not workspace.exists() and not workspace.is_symlink(), "fresh_workspace_required")
    workspace.mkdir(mode=0o700, parents=True, exist_ok=False)
    results = []
    db = workspace / "registry.sqlite3"
    receipt = {"scope": "pinned original intake for human review, not scientific acceptance",
               "planned": plan(selected), "results": results, "reopened": False,
               "index_created": None, "model_loaded": None, "scientific_review": "NOT_REVIEWED"}

    def forbidden_model():
        raise AssertionError("review replay must not load a model")

    with own_workspace(workspace):
        with (workspace / "factory-pilot.json").open("x", encoding="utf-8") as stream:
            json.dump({"schema": "local-rag-factory-pilot.v1"}, stream)
        write_json(workspace / "q08-replay-receipt.json", receipt)
        service = FactoryJobs(workspace / "factory", db, e5=workspace / "unconfigured-model", loader=forbidden_model,
                              work=work, private_limit=private_limit)
        try:
            for group in sorted({i["original"]["group"] for i in selected}):
                service.create_corpus("paper-" + group.lower(), "Q08 pinned review " + group)
            # One selected PDF per job; preserves all normal product checks and
            # allows inspection/retry of the failed job without redoing others.
            for item in selected:
                row, pin = item["original"], item["conversion"]
                corpus = "paper-" + row["group"].lower()
                raw = cached_pdf(papers, row)
                from io import BytesIO
                job = service.new_upload(corpus)
                uploaded = service.upload(job["id"], row["filename"], len(raw), BytesIO(raw))
                require(uploaded["sha256"] == row["sha256"], "upload_pin_mismatch")
                service.start_conversion(job["id"])
                service.worker.join(timeout=75)
                require(not service.worker.is_alive(), "conversion_timeout")
                final = service.get(job["id"])
                require(final["phase"] == "converted" and len(final["documents"]) == 1
                        and not final["rejected"], "conversion_failed")
                ident = final["documents"][0]
                doc, side, md = service.get_document(ident)
                require(doc["source"]["sha256"] == row["sha256"] and not doc["approved"]
                        and doc["revision"] == 0 and side["pdf_page_count"] == row["pages"],
                        "unexpected_document_state")
                try:
                    service.build(corpus, "replace", [ident], None)
                except ValueError as exc:
                    require(str(exc) in DENIALS, "unexpected_build_denial")
                    denial = str(exc)
                else:
                    raise RuntimeError("unapproved_document_staged")
                # A converter or dependency may have changed since the historic
                # receipt; original identity remains exact, old review does NOT.
                from factory_preview import PNG
                page = next((p[0] for p in item["queue"] if p[4]), 1)
                require(service.pdf_page_preview(ident, page).startswith(PNG), "page_preview_failed")
                results.append({"doi": row["doi"], "sha256": row["sha256"],
                                "document_id": ident, "job_id": job["id"],
                                "markdown_pin_match": digest(md.read_bytes()) == pin["markdown_sha256"],
                                "sidecar_pin_match": doc["sidecar_sha256"] == pin["sidecar_sha256"],
                                "preview_page": page, "build_denial": denial,
                                "scientific_review": "NOT_REVIEWED"})
                write_json(workspace / "q08-replay-receipt.json", receipt)
            require(not db.exists() and service.embedder is None, "forbidden_index_or_model")
        finally:
            service.close()
        # Check actual persisted review state with a fresh service instance.
        service = FactoryJobs(workspace / "factory", db, e5=workspace / "unconfigured-model", loader=forbidden_model,
                              work=work, private_limit=private_limit)
        try:
            require({d["id"] for d in service.documents()} ==
                    {r["document_id"] for r in results}, "reopen_membership_mismatch")
            for r in results:
                doc, _, _ = service.get_document(r["document_id"])
                require(not doc["approved"] and doc["source"]["sha256"] == r["sha256"],
                        "reopen_pin_mismatch")
        finally:
            service.close()
        receipt.update(reopened=True, index_created=False, model_loaded=False)
        write_json(workspace / "q08-replay-receipt.json", receipt)
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("plan", "acquire", "stage"))
    parser.add_argument("--doi", action="append", required=True, help="exact pinned DOI; repeat up to 12")
    parser.add_argument("--papers", type=Path)
    parser.add_argument("--workspace", type=Path)
    parser.add_argument("--quota-mib", type=int, default=256)
    args = parser.parse_args()
    selected = select(frozen_catalog(), args.doi)
    if args.action == "plan":
        result = plan(selected)
    elif args.papers is None:
        parser.error("--papers required")
    elif args.action == "acquire":
        result = acquire(selected, args.papers)
    elif args.workspace is None:
        parser.error("--workspace required")
    else:
        result = stage(selected, args.papers, args.workspace, quota_mib=args.quota_mib)
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
