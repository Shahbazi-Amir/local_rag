"""Audit RTL column ordering against independently pinned fixture geometry."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import sys
import unicodedata

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from knowledge_ingest import extract_source, ExtractedSource


def main():
    import fitz

    with TemporaryDirectory() as work:
        path = Path(work) / "columns.pdf"
        with fitz.open() as pdf:
            page = pdf.new_page(width=600, height=800)
            for box, text, align in (
                ((45, 80, 250, 110), "ستون چپ نخست", "left"),
                ((350, 40, 550, 70), "ستون راست نخست", "right"),
                ((45, 130, 250, 160), "ستون چپ دوم", "left"),
                ((350, 100, 550, 130), "ستون راست دوم", "right"),
            ):
                page.insert_htmlbox(box, f'<p dir="rtl" style="text-align:{align}">{text}</p>')
            page.insert_text((180, 205), "Section separator that extends across both columns")
            pdf.save(path)
        native = extract_source(path)
        ordered = extract_source(path, pdf_order="rtl-two-columns")
        assert isinstance(native, ExtractedSource) and isinstance(ordered, ExtractedSource)
        by_box = dict(ordered.bounds)
        actual = []
        for key, text in ordered.parts:
            x0, y0, x1, _ = by_box[key]
            if x0 < 300 < x1:
                actual.append("separator")
            else:
                assert any("\u0600" <= char <= "\u06ff" for char in unicodedata.normalize("NFKC", text)), (key, text, by_box[key])
                actual.append(("right" if x0 >= 300 else "left") + ("-1" if y0 < (85 if x0 >= 300 else 120) else "-2"))
        expected = ["right-1", "right-2", "left-1", "left-2", "separator"]
        assert actual == expected, actual
        assert dict(native.parts) == dict(ordered.parts)
        assert [key for key, _ in native.parts] != [key for key, _ in ordered.parts]
        return {"exit": 0, "source_sha256": ordered.source_sha256, "extractor": ordered.extractor,
                "expected": expected, "actual": actual, "locators_preserved": len(by_box)}


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
