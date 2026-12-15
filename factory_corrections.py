"""Explicit, review-only corrections to existing PDF regions.

A correction is not a new native extraction. Source geometry and prior text
remain auditable; offsets of edited passages refer to the reviewed Markdown.
No inferred number, missing cell, or replacement locator is manufactured.
"""
from copy import deepcopy
from hashlib import sha256
import json
from math import isfinite
import re
from unicodedata import decimal

from document_conversion import render_blocks, table_markdown, markdown_blocks
from scientific_conversion import has_unmapped_glyphs

# Preserve notation that changes a numeric assertion even when digits do not.
# This is a conservative lexical guard, not a mathematical or linguistic parser.
NUMBER = re.compile(
    r"(?:(?<!\w)(?:منفی|مثبت|minus|plus)[ \t\u200c]+|[+\-−±∓][ \t]*)?"
    r"(?:[\^_][ \t]*\{?[ \t]*)?"
    r"(?:\d+(?:[.,٫٬/:]\d+)*(?:[eE][+\-−]?\d+)?"
    r"|[⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻]+|[₀₁₂₃₄₅₆₇₈₉₊₋]+)"
    r"(?:[ \t]*[%٪])?",
    re.IGNORECASE,
)


def number_sequence(text):
    """Lexical audit only: digit script canonical; sign, notation and order retained."""
    return ["".join(str(decimal(c)) if c.isdecimal() else c for c in m.group())
            for m in NUMBER.finditer(text)]


def numeric_audit(before, after, confirmed):
    if type(confirmed) is not bool:
        raise ValueError("invalid_numeric_confirmation")
    old, new = number_sequence(before), number_sequence(after)
    changed = old != new
    if changed and not confirmed:
        raise ValueError("numeric_change_confirmation_required")

    def record(values):
        return {"count": len(values), "first_32": values[:32],
                "sha256": sha256(json.dumps(values, ensure_ascii=False,
                                            separators=(",", ":")).encode()).hexdigest()}

    return {"schema": "numeric-audit.v2", "changed": changed, "confirmed": confirmed if changed else False,
            "before": record(old), "after": record(new)}


def _located(row):
    box = row.get("bbox")
    return (isinstance(box, (tuple, list)) and len(box) == 4
            and all(type(v) in (int, float) and isfinite(v) for v in box)
            and box[0] < box[2] and box[1] < box[3])


def _remember(row):
    if "source_text" not in row:
        row["source_text"] = row["text"]
        row["source_range"] = row.get("original_range")
    row["original_range"] = None
    row["located_correction"] = True


def correct_located_pdf(sidecar, patch, confirmed):
    """Edit one existing located paragraph/formula or one actual table cell."""
    if not sidecar.get("parser", "").startswith("df-native.") or ":pdf." not in sidecar["parser"]:
        raise ValueError("located_pdf_required")
    if (not isinstance(patch, dict) or set(patch) - {"block_id", "cell_part", "text"}
            or not isinstance(patch.get("block_id"), str)
            or not isinstance(patch.get("text"), str)):
        raise ValueError("invalid_located_correction")
    value = patch["text"]
    if len(value.encode()) > 16384 or "\0" in value or has_unmapped_glyphs(value):
        raise ValueError("invalid_located_correction")
    blocks = deepcopy(sidecar["blocks"])
    matches = [b for b in blocks if b.get("id") == patch["block_id"]]
    if len(matches) != 1:
        raise ValueError("located_region_not_found")
    block = matches[0]
    if not block.get("page") or not _located(block):
        raise ValueError("located_region_not_found")
    target = block
    if block["type"] == "table":
        cells = [c for c in block.get("cells", []) if c.get("part") == patch.get("cell_part")]
        if len(cells) != 1 or not _located(cells[0]):
            raise ValueError("located_region_not_found")
        target = cells[0]
        row_ids = sorted({c["row"] for c in block["cells"]})
        row, col = row_ids.index(target["row"]), target["column"] - 1
        if not (0 <= row < len(block["rows"]) and 0 <= col < len(block["rows"][row])
                and block["rows"][row][col] == target["text"]):
            raise ValueError("invalid_table_cell_mapping")
    else:
        if "cell_part" in patch or block["type"] not in ("paragraph", "formula") or not value.strip():
            raise ValueError("invalid_located_correction")
        if block["type"] == "formula":
            if not (value.startswith("$$") and value.endswith("$$") and value.count("$$") == 2
                    and value[2:-2].strip()):
                raise ValueError("invalid_located_correction")
        elif re.search(r"\n[ \t]*\n", value.strip()):
            raise ValueError("invalid_located_correction")
    if value == target["text"]:
        raise ValueError("unchanged_correction")
    audit = numeric_audit(target["text"], value, confirmed)
    _remember(target)
    target["text"] = value
    if target is not block:
        _remember(block)
        block["rows"][row][col] = value
        block["text"] = table_markdown(block["rows"])
    markdown = render_blocks(blocks)
    # Recompute all previously edited ranges if a preceding block changes size.
    # Never present derived or reviewed text as a native source-character span.
    for b in blocks:
        if b.get("located_correction"):
            b["revision_range"] = list(b["markdown_range"])
    return blocks, markdown, {"block_id": block["id"], "part": target["part"],
                              "page": block["page"], "numbers": audit}


def _missing_pages(sidecar):
    pages=sidecar.get("pages_without_text", [])
    if not isinstance(pages,list) or any(type(p) is not int or p<1 for p in pages) or len(set(pages))!=len(pages):
        raise ValueError("ocr_page_transcription_required")
    return sorted(pages)


def require_scan_transcription(sidecar, revision, markdown=None):
    """Validate explicit per-page coverage against the exact pinned revision.

    Attestation by a reviewer is not independent proof of transcription accuracy.
    Page-only locator is not a native bounding box.
    """
    if "pdf_digit_mapping_review_required" in sidecar["warnings"] or sidecar.get("repair_required_pages"):
        require_page_repair(sidecar, revision, markdown)
        return
    pages=_missing_pages(sidecar)
    if not pages and "ocr_review_required" not in sidecar["warnings"]:
        return
    coverage=sidecar.get("scan_coverage")
    blocks=[b for b in sidecar["blocks"] if b.get("manual_scan_transcription") is True] if "blocks" in sidecar else []
    if (not pages or type(revision) is not int or revision<1 or not isinstance(coverage,dict)
            or coverage.get("schema")!="scan-coverage.v1" or coverage.get("revision")!=revision
            or sidecar.get("revision")!=revision or coverage.get("source_sha256")!=sidecar.get("source",{}).get("sha256")
            or coverage.get("markdown_sha256")!=sidecar.get("markdown_sha256")
            or not isinstance(markdown,str) or sha256(markdown.encode()).hexdigest()!=coverage.get("markdown_sha256")
            or sidecar.get("correction",{}).get("method")!="scan_transcription"
            or not isinstance(coverage.get("pages"),list) or len(coverage["pages"])!=len(pages)
            or len(blocks)!=len(pages)):
        raise ValueError("ocr_page_transcription_required")
    cursor=coverage.get("base_end")
    if type(cursor) is not int or not 0<=cursor<=len(markdown):
        raise ValueError("ocr_page_transcription_required")
    for page,row,block in zip(pages,coverage["pages"],blocks,strict=True):
        text=block.get("text")
        bounds=block.get("revision_range")
        if (not isinstance(row,dict) or row.get("page")!=page or block.get("page")!=page
                or block.get("part")!=f"page:{page}:manual-transcription" or block.get("bbox") is not None
                or block.get("original_range") is not None or not isinstance(text,str) or not text.strip()
                or row.get("block_id")!=block.get("id") or row.get("text_sha256")!=sha256(text.encode()).hexdigest()
                or not isinstance(bounds,list) or len(bounds)!=2 or any(type(n) is not int for n in bounds)
                or bounds[0]!=cursor or not 0<=bounds[0]<bounds[1]<=len(markdown) or markdown[bounds[0]:bounds[1]]!=text
                or markdown[bounds[1]:bounds[1]+2]!="\n\n"):
            raise ValueError("ocr_page_transcription_required")
        cursor=bounds[1]+2
    if cursor!=len(markdown):
        raise ValueError("ocr_page_transcription_required")


def scan_transcription(sidecar, markdown, pages, revision, confirmed):
    """Replace only the page-transcription appendix, with one explicit text per missing page."""
    missing=_missing_pages(sidecar)
    if not missing or not isinstance(pages,list) or len(pages)!=len(missing):
        raise ValueError("scan_page_coverage_required")
    by_page={}
    for row in pages:
        if (not isinstance(row,dict) or set(row)!={"page","text","attested"}
                or type(row["page"]) is not int or row["page"] not in missing or row["page"] in by_page
                or row["attested"] is not True or not isinstance(row["text"],str)
                or not row["text"].strip() or len(row["text"].encode())>256*1024
                or "\0" in row["text"] or has_unmapped_glyphs(row["text"])):
            raise ValueError("scan_page_coverage_required")
        by_page[row["page"]]=row["text"].strip()
    blocks=deepcopy(sidecar["blocks"])
    old=[b for b in blocks if b.get("manual_scan_transcription") is True]
    if old:
        # Only remove the exact, previously generated appendix. Never guess a range.
        require_scan_transcription(sidecar,revision-1,markdown)
        markdown=markdown[:sidecar["scan_coverage"]["base_end"]]
        blocks=[b for b in blocks if b.get("manual_scan_transcription") is not True]
    base=markdown
    if base and not base.endswith("\n\n"):
        base+="\n\n"
    md=base
    rows=[]
    for page in missing:
        text=by_page[page]
        ident=sha256(f"{sidecar['source']['sha256']}:{revision}:{page}:manual-transcription".encode()).hexdigest()
        lo,hi=len(md),len(md)+len(text)
        blocks.append({"id":ident,"type":"paragraph","text":text,"part":f"page:{page}:manual-transcription",
                       "page":page,"bbox":None,"original_range":None,"revision_range":[lo,hi],
                       "markdown_range":[lo,hi],"manual_scan_transcription":True})
        rows.append({"page":page,"block_id":ident,"text_sha256":sha256(text.encode()).hexdigest()})
        md+=text+"\n\n"
    audit=numeric_audit(" ".join(b["text"] for b in old)," ".join(by_page[p] for p in missing),confirmed)
    coverage={"schema":"scan-coverage.v1","source_sha256":sidecar["source"]["sha256"],"revision":revision,
              "markdown_sha256":sha256(md.encode()).hexdigest(),"base_end":len(base),"pages":rows}
    return blocks,md,coverage,{"numbers":audit}


def _repair_pages(sidecar):
    pages=sidecar.get("repair_required_pages", [])
    total=sidecar.get("pdf_page_count")
    if (type(total) is not int or total<1 or not isinstance(pages,list) or not pages
            or any(type(p) is not int or not 1<=p<=total for p in pages)
            or sorted(set(pages))!=pages):
        raise ValueError("pdf_page_repair_required")
    audit=sidecar.get("digit_audit") or {}
    flagged={p["page"] for p in audit.get("pages",[]) if p.get("disagreements")}
    required=flagged | set(_missing_pages(sidecar)) | {p["page"] for p in sidecar.get("excluded_parts",[]) if p.get("page")}
    if not flagged or not required.issubset(pages):
        raise ValueError("pdf_page_repair_required")
    return pages


def require_page_repair(sidecar, revision, markdown):
    pages=_repair_pages(sidecar)
    coverage=sidecar.get("page_repair_coverage")
    if (type(revision) is not int or revision<1 or not isinstance(markdown,str)
            or not isinstance(coverage,dict) or coverage.get("schema")!="page-repair.v1"
            or coverage.get("revision")!=revision or sidecar.get("revision")!=revision
            or coverage.get("source_sha256")!=sidecar["source"]["sha256"]
            or coverage.get("markdown_sha256")!=sha256(markdown.encode()).hexdigest()
            or coverage.get("markdown_sha256")!=sidecar.get("markdown_sha256")
            or sidecar.get("correction",{}).get("method")!="page_repair"):
        raise ValueError("pdf_page_repair_required")
    blocks=sidecar["blocks"]
    if (any(type(b.get("page")) is not int or b["page"]<1 for b in blocks)
            or [b["page"] for b in blocks]!=sorted(b["page"] for b in blocks)
            or render_blocks(deepcopy(blocks))!=markdown
            or any(b.get("manual_page_repair") and b["page"] not in pages for b in blocks)):
        raise ValueError("pdf_page_repair_required")
    rows=[]
    for page in pages:
        group=[b for b in blocks if b["page"]==page]
        if not group:
            raise ValueError("pdf_page_repair_required")
        pins=[]
        for i,b in enumerate(group,1):
            lo,hi=b.get("markdown_range",[-1,-1])
            if (b.get("manual_page_repair") is not True or b.get("bbox") is not None
                    or b.get("original_range") is not None or not b["text"].strip()
                    or has_unmapped_glyphs(b["text"]) or b.get("revision_range")!=[lo,hi]
                    or b["part"]!=f"page:{page}:manual-transcription:block:{i}"
                    or not 0<=lo<hi<=len(markdown) or markdown[lo:hi]!=b["text"]):
                raise ValueError("pdf_page_repair_required")
            pins.append({"block_id":b["id"],"text_sha256":sha256(b["text"].encode()).hexdigest()})
        rows.append({"page":page,"blocks":pins})
    if coverage.get("pages")!=rows:
        raise ValueError("pdf_page_repair_required")


def repair_pdf_pages(sidecar, markdown, pages, revision, confirmed):
    """Initial repair covers all flagged pages; later revisions may add or redo pages.

    Prior complete page coverage must validate before carrying any page forward.
    New coverage always pins the full union of required and reviewed pages.
    """
    required=set(_repair_pages(sidecar))
    carried=bool(sidecar.get("page_repair_coverage"))
    if carried:
        require_page_repair(sidecar, revision-1, markdown)
    total=sidecar["pdf_page_count"]
    if not isinstance(pages,list) or not 1<=len(pages)<=total:
        raise ValueError("pdf_page_repair_required")
    by_page={}
    for row in pages:
        if (not isinstance(row,dict) or set(row)!={"page","text","attested"}
                or type(row["page"]) is not int or not 1<=row["page"]<=total or row["page"] in by_page
                or row["attested"] is not True or not isinstance(row["text"],str)
                or not row["text"].strip() or len(row["text"].encode())>256*1024
                or "\0" in row["text"] or has_unmapped_glyphs(row["text"])):
            raise ValueError("pdf_page_repair_required")
        by_page[row["page"]]=row["text"]
    if not carried and not required.issubset(by_page):
        raise ValueError("pdf_page_repair_required")
    all_pages=sorted(required | set(by_page))
    old=deepcopy(sidecar["blocks"])
    if any(type(b.get("page")) is not int or not 1<=b["page"]<=total for b in old):
        raise ValueError("pdf_page_repair_required")
    blocks=[b for b in old if b["page"] not in by_page]
    for page,text_value in sorted(by_page.items()):
        group=[]
        for i,block in enumerate(markdown_blocks(text_value),1):
            text=block["text"].rstrip("\r\n")
            ident=sha256(f"{sidecar['source']['sha256']}:{revision}:{page}:{i}:page-repair".encode()).hexdigest()
            block.update(id=ident,text=text,page=page,part=f"page:{page}:manual-transcription:block:{i}",
                         bbox=None,original_range=None,manual_page_repair=True)
            group.append(block)
        if not group:
            raise ValueError("pdf_page_repair_required")
        blocks.extend(group)
    blocks.sort(key=lambda b:b["page"])
    edited=render_blocks(blocks)
    for block in blocks:
        if block.get("manual_page_repair") or block.get("located_correction"):
            block["revision_range"]=block["markdown_range"]
    rows=[]
    for page in all_pages:
        group=[b for b in blocks if b["page"]==page]
        if not group or any(b.get("manual_page_repair") is not True for b in group):
            raise ValueError("pdf_page_repair_required")
        rows.append({"page":page,"blocks":[{"block_id":b["id"],
                   "text_sha256":sha256(b["text"].encode()).hexdigest()} for b in group]})
    details={"numbers":numeric_audit(markdown,edited,confirmed),
             "submitted_pages":sorted(by_page),"carried_pages":sorted(required-set(by_page))}
    coverage={"schema":"page-repair.v1","source_sha256":sidecar["source"]["sha256"],"revision":revision,
              "markdown_sha256":sha256(edited.encode()).hexdigest(),"pages":rows}
    return blocks,edited,coverage,details
