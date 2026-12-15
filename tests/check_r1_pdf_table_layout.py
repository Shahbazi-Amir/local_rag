"""Audit page geometry and table cells on the original Persian PDF."""
import argparse
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from knowledge_ingest import extract_source, ExtractedSource


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pdf", type=Path, required=True)
    args = parser.parse_args()
    import fitz

    result = extract_source(args.pdf, pdf_tables=True)
    assert isinstance(result, ExtractedSource), result
    cells = {key: value for key, value in result.parts if ":table:" in key}
    bodies = [key for key, _ in result.parts if ":block:" in key]
    bounds = dict(result.bounds)
    first = [key for key in bodies if key.startswith("page:1:")]
    assert len(first) == 26 and all(bounds[a][1] <= bounds[b][1] for a, b in zip(first, first[1:]))
    first_table = [key for key in cells if key.startswith("page:1:table:1:")]
    assert len(first_table) == 10
    assert len(bounds) == len(result.parts)
    assert all(x0 < x1 and y0 < y1 for x0, y0, x1, y1 in bounds.values())
    with TemporaryDirectory() as work:
        path = Path(work) / "blank.pdf"
        with fitz.open() as pdf:
            pdf.new_page()
            pdf.save(path)
        optical = extract_source(path, pdf_ocr_language="fas")
        assert optical.reason in ("ocr_unavailable", "no_extractable_text"), optical
    print(json.dumps({"exit": 0, "source_sha256": result.source_sha256,
                      "body_blocks": len(bodies), "table_cells": len(cells),
                      "first_page_blocks_ordered_by_y": len(first),
                      "first_page_cells": len(first_table),
                      "ocr_blank_status": optical.reason}, indent=2))


if __name__ == "__main__":
    main()
