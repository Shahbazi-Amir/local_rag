"""Evaluate the fixed default OCR backend on six pinned real document crops."""

import argparse
from collections import Counter
from hashlib import file_digest, sha256
import json
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory
from time import perf_counter
from unicodedata import decimal

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from check_lr01_ocr import distance
from knowledge import normalize_persian
from knowledge_ingest import ExtractedSource, extract_source
from light_runtime import run_experiment
from persian_ocr import TesseractPersian

REVISION = "67ef746ba3355c05cacb0dba4c09a63586b32e9c"
PARQUET_SHA = "0ff71e9d9b027377d24b5a11d1a76a6fb87272b8a7c20de026b39e1996d1a557"


def number_tokens(text):
    return ["".join(str(decimal(char)) if char.isdecimal() else char for char in token)
            for token in re.findall(r"\d+(?:[.,٫٬]\d+)*", text)]


def evaluate(row, engine, work):
    import fitz

    image = row["image"]["bytes"]
    assert sha256(image).hexdigest() == row["image_sha256"]
    pdf = work / f"crop-{row['id']}.pdf"
    with fitz.open() as document:
        page = document.new_page(width=row["width"], height=row["height"])
        rect = page.rect
        page.insert_image(rect, stream=image)
        assert not page.get_text().strip()
        document.save(pdf)
    t0 = perf_counter()
    result = extract_source(pdf, pdf_ocr_language="fas", pdf_ocr_backend=engine)
    elapsed = perf_counter() - t0
    if isinstance(result, ExtractedSource):
        output = " ".join(text for _, text in result.parts)
        assert len(result.parts) == len(result.bounds)
        assert all(key.startswith("page:1:ocr-block:") and
                   0 <= box[0] < box[2] <= rect.width and 0 <= box[1] < box[3] <= rect.height
                   for key, box in result.bounds)
        locators = len(result.bounds)
    else:
        assert result.reason == "no_extractable_text", result.reason
        output, locators = "", 0

    # Markdown column boundaries and delimiter lines are reference annotations.
    raw_reference = re.sub(r"(?m)^[\s|:\-]+$", "", row["text"]).replace("|", " ")
    reference = normalize_persian(raw_reference, "persian.v2").text
    observed = normalize_persian(output, "persian.v2").text
    ref_numbers, found_numbers = number_tokens(reference), number_tokens(observed)
    return {"id": row["id"], "category": row["category"], "source_page": row["source_page"],
            "image_sha256": row["image_sha256"], "reference_characters": len(reference),
            "reference_words": len(reference.split()), "locators": locators,
            "cer": distance(reference, observed) / len(reference),
            "wer": distance(reference.split(), observed.split()) / len(reference.split()),
            "number_tokens_expected": len(ref_numbers),
            "number_tokens_matching": sum((Counter(ref_numbers) & Counter(found_numbers)).values()),
            "number_tokens_exact_sequence": ref_numbers == found_numbers,
            "elapsed_seconds": elapsed}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--runtime", type=Path, required=True)
    parser.add_argument("--data-sha", required=True, help="SHA-256 of OCR language data")
    args = parser.parse_args()
    with args.data.open("rb") as stream:
        if file_digest(stream, "sha256").hexdigest() != PARQUET_SHA:
            parser.error("dataset SHA mismatch")
    import pyarrow.parquet as pq

    rows = sorted(pq.read_table(args.data, use_threads=False).to_pylist(), key=lambda row: row["id"])
    tables = [row for row in rows if row["category"] == "Table"]
    pages = {row["source_page"] for row in tables}
    selected = tables.copy()
    for row in rows:
        if row["category"] == "Text" and row["source_page"] not in pages:
            selected.append(row)
            pages.add(row["source_page"])
            if len(selected) == 6:
                break
    assert len(tables) == 2 and len(selected) == len(pages) == 6
    engine = TesseractPersian(args.runtime, args.data_sha, dpi=72)
    with TemporaryDirectory() as work:
        results = [evaluate(row, engine, Path(work)) for row in selected]
    print(json.dumps({"exit": 0, "dataset_revision": REVISION, "parquet_sha256": PARQUET_SHA,
                      "backend": engine.revision, "split": "external-test-fixed-default",
                      "raster_policy": "native source pixel dimensions", "crops": results}, indent=2))


if __name__ == "__main__":
    raise SystemExit(run_experiment(main))
