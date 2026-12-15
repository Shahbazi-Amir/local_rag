"""Fixed DEV intervention and independent second publisher abstract.

Only public CC BY material in memory; no text/artifact disclosure. The
previous article is pinned; second article selected before extraction.
Measure spacing flags, explicit unmapped Unicode, numeric sequence, and
geometry retention. This does not auto-correct source text.
"""
from collections import Counter
from hashlib import sha256
from io import BytesIO
import argparse
import json
from pathlib import Path
import re
import resource
from time import perf_counter

from factory_corrections import number_sequence
from q02_public_pdf_benchmark import abstract_from_html, align_words, fetch, norm, score
from scientific_conversion import has_unmapped_glyphs
from check_lr01_ocr import distance

SOURCES = (
    {"doi": "10.34172/mj.026.35318",
     "html": "https://mj.tbzmed.ac.ir/fa/Article/mj-35318",
     "pdf": "https://mj.tbzmed.ac.ir/PDF/mj-48-166.pdf",
     "page": 4, "split": "previous-dev-diagnostic",
     "pdf_sha256": "4972ee0de8c494188dfd88ca564a12f7bd9fe49d55021c59487b59e0fa3aae4f",
     "reference_sha256": "5d8d5edeb983bca8f8b043b7974ab922e700363da3bfffbe365477633943dea1"},
    {"doi": "10.34172/mj.2023.017",
     "html": "https://mj.tbzmed.ac.ir/fa/Article/mj-30931",
     "pdf": "https://mj.tbzmed.ac.ir/PDF/mj-45-101.pdf",
     "page": 4, "split": "new-external-diagnostic-fixed-before-run"},
)


def evaluate_text(reference, observed):
    s = score(reference, observed)
    span, _ = align_words(reference, norm(observed))
    old, new = number_sequence(reference), number_sequence(span)
    s["strict_numeric_tokens"] = {
        "reference": len(old), "observed": len(new),
        "matching_multiset": sum((Counter(old) & Counter(new)).values()),
        "exact_sequence": old == new,
        "edit_distance": distance(old, new),
    }
    return s


def text_blocks(page, flags):
    return [b for b in page.get_text("blocks", flags=flags, sort=False)
            if b[6] == 0 and b[4].strip()]


def key(b):
    # Compare original page boxes, not assumed block number equality.
    return tuple(round(v, 2) for v in b[:4])


def run_one(source):
    import fitz
    from pypdf import PdfReader

    start = perf_counter()
    html = fetch(source["html"], 2 * 1024**2)
    reference = abstract_from_html(html, doi=source["doi"])
    raw = fetch(source["pdf"], 20 * 1024**2)
    pdf_hash = sha256(raw).hexdigest()
    reference_hash = sha256(reference.encode()).hexdigest()
    if (source.get("pdf_sha256", pdf_hash) != pdf_hash
            or source.get("reference_sha256", reference_hash) != reference_hash):
        raise ValueError("pinned_dev_source_changed")
    if not raw.startswith(b"%PDF-"):
        raise ValueError("not_pdf")
    receipt = {**source, "status": "MEASURED", "license": "CC-BY-4.0",
               "html_sha256": sha256(html).hexdigest(), "pdf_sha256": pdf_hash,
               "reference_sha256": reference_hash, "pdf_bytes": len(raw),
               "pymupdf": fitz.VersionBind, "reference_chars": len(reference),
               "reference_words": len(reference.split())}
    with fitz.open(stream=raw, filetype="pdf") as doc:
        if not source["page"] <= len(doc) <= 30 or doc.needs_pass:
            raise ValueError("unexpected_pdf_page_count")
        receipt["pages"] = len(doc)
        page = doc[source["page"] - 1]
        baseline = fitz.TEXTFLAGS_TEXT
        inhibit = fitz.TEXT_INHIBIT_SPACES
        cid = getattr(fitz, "TEXT_USE_CID_FOR_UNKNOWN_UNICODE", None)
        arms = {"native_default": baseline,
                "no_inferred_spaces": baseline | inhibit}
        if cid is not None:
            arms.update(strict_unicode=baseline & ~cid,
                        strict_unicode_no_inferred_spaces=(baseline | inhibit) & ~cid)
        receipt["strict_flag_supported"] = cid is not None
        baseline_blocks = text_blocks(page, baseline)
        boxes = Counter(key(b) for b in baseline_blocks)
        receipt["arms"] = {}
        for name, flags in arms.items():
            t = perf_counter()
            text = page.get_text("text", flags=flags, sort=False)
            blocks = text_blocks(page, flags)
            other = Counter(key(b) for b in blocks)
            result = evaluate_text(reference, text)
            result.update(flags=flags, blocks=len(blocks),
                          matching_box_count=sum((boxes & other).values()),
                          exact_box_multiset=boxes == other,
                          replacement_characters=text.count("\ufffd"),
                          elapsed_seconds=perf_counter() - t)
            receipt["arms"][name] = result
        if cid is not None:
            strict = text_blocks(page, baseline & ~cid)
            base_by_box = {key(b): b for b in baseline_blocks if boxes[key(b)] == 1}
            strict_counts = Counter(key(b) for b in strict)
            receipt["strict_encoding_audit"] = {
                "strict_blocks_with_replacement": sum("\ufffd" in b[4] for b in strict),
                "unique_box_hidden_encoding_risk": sum(
                    "\ufffd" in b[4] and strict_counts[key(b)] == 1
                    and key(b) in base_by_box and not has_unmapped_glyphs(base_by_box[key(b)][4])
                    for b in strict),
                "interpretation": "raw CID fallback can conceal uncertain Unicode; not corrected automatically",
            }
    t = perf_counter()
    text = PdfReader(BytesIO(raw)).pages[source["page"] - 1].extract_text() or ""
    receipt["pypdf"] = {**evaluate_text(reference, text), "elapsed_seconds": perf_counter()-t}
    receipt["elapsed_seconds"] = perf_counter()-start
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--receipt", type=Path, required=True)
    args = parser.parse_args()
    outcomes = []
    for src in SOURCES:
        try:
            outcomes.append(run_one(src))
        except Exception as exc:
            # Do not log publisher page text, email addresses, or raw exceptions.
            label = str(exc) if isinstance(exc, ValueError) and re.fullmatch(r"[a-z_]+", str(exc)) else type(exc).__name__
            outcomes.append({**src, "status": "BLOCKED_OR_FAILED", "error": label})
    result = {"schema": "q02-pdf-flags.v1", "articles": outcomes,
              "peak_rss_kib_linux": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
              "acceptance": "NOT_ACCEPTED; diagnostic abstracts, no whole-document, table or formula adjudication"}
    args.receipt.parent.mkdir(parents=True,exist_ok=True)
    args.receipt.write_text(json.dumps(result, indent=2))
    print(json.dumps(result, indent=2))
    return 0 if all(x["status"] == "MEASURED" for x in outcomes) else 1


if __name__ == "__main__":
    raise SystemExit(main())
