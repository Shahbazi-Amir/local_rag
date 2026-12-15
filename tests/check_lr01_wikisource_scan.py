"""Measure Persian OCR on two actual image-only pages matched to Wikisource."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from light_runtime import run_experiment
from check_lr01_ocr import distance
from knowledge import normalize_persian
from knowledge_ingest import ExtractedSource, extract_source
from persian_ocr import TesseractPersian


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--runtime", type=Path, required=True)
    parser.add_argument("--data-sha", required=True)
    parser.add_argument("--dpi", type=int, default=200)
    parser.add_argument("--segmentation", choices=("auto", "single-block"), default="auto")
    parser.add_argument("--preprocess", choices=("none", "autocontrast"), default="none")
    args = parser.parse_args()
    from bs4 import BeautifulSoup
    import fitz

    originals = [4, 11]
    engine = TesseractPersian(args.runtime, args.data_sha, args.dpi,
                              segmentation=args.segmentation, preprocess=args.preprocess)
    with TemporaryDirectory() as work:
        subset = Path(work) / "selected.pdf"
        page_rects = []
        with fitz.open(args.source / "source.pdf") as book, fitz.open() as selected:
            for number in originals:
                page = book[number - 1]
                assert not page.get_text().strip() and page.get_images()
                page_rects.append(page.rect)
                selected.insert_pdf(book, from_page=number - 1, to_page=number - 1)
            selected.save(subset)
        t0 = perf_counter()
        extraction = extract_source(subset, pdf_ocr_language="fas", pdf_ocr_backend=engine)
        if not isinstance(extraction, ExtractedSource):
            raise RuntimeError(extraction.reason)
        results = []
        bounds = dict(extraction.bounds)
        for i, original in enumerate(originals, 1):
            raw = (args.source / f"page{original}.html").read_bytes()
            soup = BeautifulSoup(raw, "html.parser")
            transcription = soup.select_one(".pagetext")
            assert transcription is not None, "Wikisource body unavailable"
            reference = normalize_persian(
                transcription.get_text(" ", strip=True), "persian.v2"
            ).text
            parts = [(name, text) for name, text in extraction.parts
                     if name.startswith(f"page:{i}:ocr-block:")]
            observed = normalize_persian(" ".join(text for _, text in parts), "persian.v2").text
            assert len(reference) > 400 and parts
            rect = page_rects[i - 1]
            assert all(rect.x0 <= bounds[key][0] < bounds[key][2] <= rect.x1 + 1
                       and rect.y0 <= bounds[key][1] < bounds[key][3] <= rect.y1 + 1
                       for key, _ in parts)
            revisions = sorted(set(re.findall(rb'oldid=(\d+)', raw)))
            numbers = lambda text: [int(value) for value in re.findall(r"\d+", text)]
            results.append({
                "original_page": original, "subset_page": i, "locators": len(parts),
                "reference_html_sha256": sha256(raw).hexdigest(),
                "reference_text_sha256": sha256(reference.encode()).hexdigest(),
                "reference_revision_candidates": [n.decode() for n in revisions],
                "reference_characters": len(reference), "reference_words": len(reference.split()),
                "cer": distance(reference, observed) / len(reference),
                "wer": distance(reference.split(), observed.split()) / len(reference.split()),
                "numbers_reference": numbers(reference), "numbers_ocr": numbers(observed),
            })
        print(json.dumps({"exit": 0, "source_sha256": sha256((args.source / "source.pdf").read_bytes()).hexdigest(),
                          "subset_sha256": sha256(subset.read_bytes()).hexdigest(),
                          "backend": engine.revision, "elapsed_seconds": perf_counter() - t0,
                          "independent_reference": "public Wikisource proofread; not validated",
                          "pages": results}, indent=2))


if __name__ == "__main__":
    raise SystemExit(run_experiment(main))
