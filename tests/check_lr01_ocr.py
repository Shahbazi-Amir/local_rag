"""Score actual isolated OCR against authored Persian scan ground truth."""

import argparse
from hashlib import file_digest, sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from light_runtime import run_experiment
from knowledge import normalize_persian
from knowledge_ingest import ExtractedSource, extract_source
from persian_ocr import TesseractPersian


def distance(source, target):
    row = list(range(len(target) + 1))
    for i, expected in enumerate(source, 1):
        next_row = [i]
        for j, actual in enumerate(target, 1):
            next_row.append(min(row[j] + 1, next_row[-1] + 1, row[j - 1] + (actual != expected)))
        row = next_row
    return row[-1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime", type=Path, required=True)
    parser.add_argument("--data-sha", required=True)
    args = parser.parse_args()
    import fitz

    texts = ["کتابخانه امروز باز است", "مرکز مرمت نسخه های خطی",
             "باغ فردا تعطیل است", "ساعت کاری از هشت تا چهار"]
    with TemporaryDirectory() as work:
        path = Path(work) / "persian-scan.pdf"
        with fitz.open() as vector, fitz.open() as scan:
            page = vector.new_page(width=640, height=800)
            for box, text in zip(((340, 70, 610, 120), (340, 140, 610, 190),
                                  (30, 70, 300, 120), (30, 140, 300, 190)), texts, strict=True):
                page.insert_htmlbox(box, f'<p dir="rtl" style="font-size:21px">{text}</p>')
            image = page.get_pixmap(dpi=200, alpha=False)
            image_page = scan.new_page(width=640, height=800)
            image_page.insert_image(image_page.rect, pixmap=image)
            assert not image_page.get_text().strip()
            scan.save(path)
        backend = TesseractPersian(args.runtime, args.data_sha)
        start = perf_counter()
        baseline = extract_source(path, pdf_ocr_language="fas", pdf_ocr_backend=backend)
        assert isinstance(baseline, ExtractedSource), baseline
        result = extract_source(path, pdf_ocr_language="fas", pdf_order="rtl-two-columns",
                                pdf_ocr_backend=backend)
        assert isinstance(result, ExtractedSource), result
        observed = " ".join(normalize_persian(text, "persian.v2").text for _, text in result.parts)
        reference = " ".join(texts)
        full_page = " ".join(normalize_persian(text, "persian.v2").text for _, text in baseline.parts)
        assert all(0 <= x0 < x1 <= 640 and 0 <= y0 < y1 <= 800
                   for _, (x0, y0, x1, y1) in result.bounds)
        order = ["right" if x0 >= 320 else "left" for _, (x0, _, _, _) in result.bounds]
        print(json.dumps({"exit": 0, "source_sha256": result.source_sha256,
                          "reference_sha256": sha256(reference.encode()).hexdigest(),
                          "backend": backend.revision, "reference": reference, "ocr": observed,
                          "whole_page_cer": distance(reference, full_page) / len(reference),
                          "whole_page_wer": distance(reference.split(), full_page.split()) / len(reference.split()),
                          "cer": distance(reference, observed) / len(reference),
                          "wer": distance(reference.split(), observed.split()) / len(reference.split()),
                          "column_order": order, "locators": len(result.bounds),
                          "elapsed_seconds": round(perf_counter() - start, 3),
                          "synthetic_scan": True}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    raise SystemExit(run_experiment(main))
