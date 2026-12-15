"""Independent publisher-HTML/PDF comparison for one licensed research article.

Fixed article and page, no private input, no remote inference, no published text.
Download content is ephemeral; output is metrics and hashes only.
"""
import argparse
from collections import Counter
from hashlib import sha256
import importlib.metadata
import json
from pathlib import Path
import re
import resource
import ssl
from tempfile import TemporaryDirectory
from time import perf_counter
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from check_lr01_ocr import distance
from check_lr01_persian_ocr193 import number_tokens
from document_conversion import convert_document
from knowledge import normalize_persian
from scientific_conversion import apply_layout_candidates

DOI = "10.34172/mj.026.35318"
PAGE = 4
HTML = "https://mj.tbzmed.ac.ir/fa/Article/mj-35318"
PDF = "https://mj.tbzmed.ac.ir/PDF/mj-48-166.pdf"
XML = "https://mj.tbzmed.ac.ir/XMLs/mj-35318"
LICENSE = "https://creativecommons.org/licenses/by/4.0/"
HOST = "mj.tbzmed.ac.ir"


def fetch(url, limit):
    request = Request(url, headers={"User-Agent": "Local-RAG-Q02-research/1.0"})
    with urlopen(request, timeout=25, context=ssl.create_default_context()) as response:
        final = urlparse(response.geturl())
        if final.scheme != "https" or final.hostname != HOST:
            raise ValueError("unexpected_source_redirect")
        data = response.read(limit + 1)
    if not data or len(data) > limit:
        raise ValueError("source_size_limit")
    return data


def norm(text):
    return normalize_persian(text, "persian.v2").text


def abstract_from_html(raw, doi=DOI):
    from bs4 import BeautifulSoup, NavigableString, Tag

    soup = BeautifulSoup(raw, "html.parser")
    whole = soup.get_text(" ", strip=True)
    license_links = [a.get("href", "") for a in soup.find_all("a")]
    if doi not in whole or not (
            "creativecommons.org/licenses/by/4.0" in whole
            or any("creativecommons.org/licenses/by/4.0" in x for x in license_links)):
        raise ValueError("publisher_identity_or_license_unverified")
    headings = [h for h in soup.find_all(["h1", "h2", "h3", "h4"])
                if norm(h.get_text(" ", strip=True)) == "چکیده"]
    if len(headings) != 1:
        raise ValueError("publisher_abstract_boundary_unverified")
    values = []
    end = False
    for node in headings[0].next_elements:
        if isinstance(node, Tag) and node.name in ("h1", "h2", "h3", "h4") and node is not headings[0]:
            break
        if not isinstance(node, NavigableString) or any(
                p.name in ("script", "style", "noscript", "h2") for p in node.parents):
            continue
        text = str(node).strip()
        if re.match(r"کلید\s*واژه", text):
            end = True
            break
        if text:
            values.append(text)
    reference = norm(" ".join(values))
    if not end or not (150 <= len(reference) <= 4000) or not reference.startswith("زمینه"):
        raise ValueError("publisher_abstract_boundary_unverified")
    return reference


def align_words(reference, observed):
    """Minimum word edit distance to a contiguous span on the preselected page.

    Free prefix/suffix only; all reference words counted, no cherry-picked words.
    Deterministic ties prefer a nonempty/longer span, then earlier end.
    """
    target = observed.split()
    expected = reference.split()
    costs = [0] * (len(target) + 1)
    starts = list(range(len(target) + 1))
    for i, word in enumerate(expected, 1):
        next_costs, next_starts = [i], [0]
        for j, candidate in enumerate(target, 1):
            options = ((costs[j] + 1, starts[j]),
                       (next_costs[-1] + 1, next_starts[-1]),
                       (costs[j - 1] + (word != candidate), starts[j - 1]))
            cost, start = min(options)
            next_costs.append(cost)
            next_starts.append(start)
        costs, starts = next_costs, next_starts
    end = min(range(len(costs)), key=lambda j: (costs[j], -(j - starts[j]), j))
    return " ".join(target[starts[end]:end]), costs[end]


def score(reference, observed):
    span, edits = align_words(reference, norm(observed))
    numbers, actual = number_tokens(reference), number_tokens(span)
    return {"reference_chars": len(reference), "reference_words": len(reference.split()),
            "aligned_chars": len(span), "aligned_words": len(span.split()),
            "cer_on_aligned_word_span": distance(reference, span) / len(reference),
            "wer_minimum_contiguous_span": edits / len(reference.split()),
            "numbers_reference": len(numbers), "numbers_found": len(actual),
            "numbers_matching_multiset": sum((Counter(numbers) & Counter(actual)).values()),
            "number_sequence_exact": numbers == actual}


def xml_inventory(raw):
    """Inventory only: no table-cell score without an unambiguous layout mapping."""
    from lxml import etree

    parser = etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False,
                             huge_tree=False)
    root = etree.fromstring(raw, parser=parser)
    if root.tag.rsplit("}", 1)[-1] != "article":
        raise ValueError("xml_not_jats")
    if DOI not in "".join(root.xpath("//*[local-name()='article-id']/text()")):
        raise ValueError("xml_identity_unverified")
    tables = root.xpath("//*[local-name()='table-wrap']")
    formulas = root.xpath("//*[local-name()='disp-formula']")
    return {"status": "inventory_only", "table_wraps": len(tables),
            "display_formulas": len(formulas), "sha256": sha256(raw).hexdigest(),
            "cell_accuracy": "NOT_MEASURED: independent cell-to-PDF mapping not adjudicated"}


def evaluate():
    import fitz
    import pdfplumber
    from pypdf import PdfReader

    receipt = {"schema": "q02-publisher-pdf.v1", "doi": DOI, "license": LICENSE,
               "sources": {"html": HTML, "pdf": PDF, "xml": XML},
               "pdf_page_one_based": PAGE, "split": "diagnostic-dev-external-single-article",
               "independent_reference": "publisher HTML abstract, not independent human adjudication",
               "versions": {p: importlib.metadata.version(p) for p in
                            ("pymupdf", "pdfplumber", "pypdf", "beautifulsoup4")}}
    start = perf_counter()
    html = fetch(HTML, 2 * 1024**2)
    reference = abstract_from_html(html)
    receipt.update(html_sha256=sha256(html).hexdigest(),
                   reference_sha256=sha256(reference.encode()).hexdigest())
    raw = fetch(PDF, 20 * 1024**2)
    receipt["pdf_sha256"] = sha256(raw).hexdigest()
    receipt["pdf_bytes"] = len(raw)
    if not raw.startswith(b"%PDF-"):
        raise ValueError("publisher_response_not_pdf")
    with TemporaryDirectory() as temp:
        path = Path(temp) / "article.pdf"
        path.write_bytes(raw)
        with fitz.open(path) as pdf:
            if not PAGE <= len(pdf) <= 30:
                raise ValueError("unexpected_page_count")
            receipt["pdf_pages"] = len(pdf)
            t = perf_counter()
            native = pdf[PAGE - 1].get_text(sort=False)
            receipt["pymupdf_native"] = {**score(reference, native),
                                        "elapsed_seconds": perf_counter() - t}
        t = perf_counter()
        _, side = convert_document(path, {"name": path.name, "sha256": receipt["pdf_sha256"]})
        blocks = side["blocks"]
        if not blocks:
            raise ValueError("factory_no_blocks")
        proposed = apply_layout_candidates(blocks, side["layout_candidates"]) if side["layout_candidates"] else blocks
        for key, group in (("factory_native", blocks), ("factory_proposal", proposed)):
            text = " ".join(b["text"] for b in group if b.get("page") == PAGE)
            receipt[key] = score(reference, text)
        boxes = [b for b in blocks if b.get("page") and b.get("bbox")]
        with fitz.open(path) as pdf:
            for block in boxes:
                x0, y0, x1, y1 = block["bbox"]
                rect = pdf[block["page"] - 1].rect
                if not (rect.x0 - 2 <= x0 < x1 <= rect.x1 + 2 and
                        rect.y0 - 2 <= y0 < y1 <= rect.y1 + 2):
                    raise ValueError("factory_locator_outside_page")
        receipt["factory"] = {"parser": side["parser"], "status": side["status"],
                              "warnings": side["warnings"], "blocks": len(blocks),
                              "page_locators_checked": len(boxes),
                              "table_blocks": sum(b["type"] == "table" for b in blocks),
                              "formula_candidates": sum(b["type"] == "formula" for b in blocks),
                              "layout_pages": [c["page"] for c in side["layout_candidates"]],
                              "excluded_parts": len(side["excluded_parts"]),
                              "elapsed_seconds": perf_counter() - t}
        t = perf_counter()
        with pdfplumber.open(path) as pdf:
            text = pdf.pages[PAGE - 1].extract_text() or ""
        receipt["pdfplumber"] = {**score(reference, text), "elapsed_seconds": perf_counter() - t}
        t = perf_counter()
        text = PdfReader(path).pages[PAGE - 1].extract_text() or ""
        receipt["pypdf"] = {**score(reference, text), "elapsed_seconds": perf_counter() - t}
    try:
        receipt["xml"] = xml_inventory(fetch(XML, 5 * 1024**2))
    except Exception as exc:
        receipt["xml"] = {"status": "BLOCKED_OR_UNVERIFIED", "error_type": type(exc).__name__}
    receipt.update(status="MEASURED", elapsed_seconds=perf_counter() - start,
                   peak_rss_kib_linux=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                   acceptance="NOT_ACCEPTED: single abstract; no full-page reference or formula/cell adjudication")
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--receipt", type=Path, required=True)
    args = parser.parse_args()
    try:
        result = evaluate()
    except Exception as exc:
        # Never output external raw content or a traceback that embeds it.
        label = str(exc) if isinstance(exc, ValueError) and re.fullmatch(r"[a-z_]+", str(exc)) else type(exc).__name__
        result = {"status": "BLOCKED_OR_FAILED", "doi": DOI, "sources": [HTML, PDF, XML],
                  "license": LICENSE, "error": label, "acceptance": "NOT_ACCEPTED"}
    args.receipt.parent.mkdir(parents=True, exist_ok=True)
    args.receipt.write_text(json.dumps(result, indent=2))
    print(json.dumps(result, indent=2))
    return 0 if result["status"] == "MEASURED" else 1


if __name__ == "__main__":
    raise SystemExit(main())
