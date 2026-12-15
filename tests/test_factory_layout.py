"""Q02 layout and excluded-source regressions; generated documents, no external data."""
from io import BytesIO
from hashlib import sha256
from check_lr01_ocr import distance
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import pymupdf

from document_conversion import convert_document
from factory_jobs import FactoryJobs, digest, write_json
from knowledge import normalize_persian
from knowledge_ingest import ExtractedSource
from scientific_conversion import suggest_rtl_page_order, apply_layout_candidates

RIGHT = ["متن ستون راست درباره پژوهش و اندازه گیری", "نتیجه ستون راست درباره داده و تحلیل"]
LEFT = ["متن ستون چپ درباره آزمایش و مشاهده", "نتیجه ستون چپ درباره مقدار و بررسی"]


def column_pdf(path):
    with pymupdf.open() as pdf:
        page = pdf.new_page(width=640, height=800)
        for text, box in zip([LEFT[0], RIGHT[0], LEFT[1], RIGHT[1]],
                             [(35, 90, 300, 160), (340, 90, 605, 160),
                              (35, 260, 300, 330), (340, 260, 605, 330)], strict=True):
            page.insert_htmlbox(pymupdf.Rect(box),
                                f'<p dir="rtl" style="font-size:15px">{text}</p>')
        pdf.save(path)


class LayoutTests(TestCase):
    def test_native_preserved_until_explicit_permutation(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            pdf = root / "columns.pdf"
            column_pdf(pdf)
            db = root / "registry.sqlite3"
            service = FactoryJobs(root / "factory", db)
            try:
                service.create_corpus("fixture", "layout fixture")
                job = service.new_upload("fixture")
                raw = pdf.read_bytes()
                service.upload(job["id"], pdf.name, len(raw), BytesIO(raw))
                service.start_conversion(job["id"])
                service.worker.join(timeout=20)
                self.assertEqual(service.get(job["id"])["phase"], "converted")
                doc, = service.documents()
                doc, side, md = service.get_document(doc["id"])
                expected = " ".join(RIGHT + LEFT)
                native = " ".join(normalize_persian(b["text"], "persian.v2").text for b in side["blocks"])
                self.assertNotEqual(native, expected)
                self.assertEqual(len(side["layout_candidates"]), 1, side)
                by_id = {b["id"]: b for b in side["blocks"]}
                order = side["layout_candidates"][0]["ordered_ids"]
                proposed = " ".join(normalize_persian(by_id[i]["text"], "persian.v2").text for i in order)
                native_cer = distance(expected, native) / len(expected)
                proposed_cer = distance(expected, proposed) / len(expected)
                print(f"Q02 authored columns: native CER={native_cer:.6f}; proposed CER={proposed_cer:.6f}",
                      flush=True)
                self.assertLess(proposed_cer, native_cer)
                self.assertLess(proposed_cer, .03)
                # The renderer/parser can corrupt a glyph in تحلیل. Do not repair
                # or silently normalize it away in a layout-only revision.
                self.assertEqual(len(side["blocks"]), 4)
                for part in {b["parent_part"] for b in side["blocks"]}:
                    children = sorted((b for b in side["blocks"] if b["parent_part"] == part),
                                      key=lambda b: b["parent_range"][0])
                    joined = "".join(b["text"] for b in children)
                    self.assertEqual(sha256(joined.encode()).hexdigest(), children[0]["parent_text_sha256"])
                    self.assertEqual(children[0]["parent_range"][0], 0)
                    self.assertEqual(children[-1]["parent_range"][1], len(joined))
                original = md.read_bytes()
                old_side = doc["sidecar_sha256"]
                with self.assertRaisesRegex(ValueError, "review_action_required"):
                    service.review(doc["id"], 0, layout=True, approve=True, reviewer="fixture", note="fixture")
                service.review(doc["id"], 0, layout=True, reviewer="fixture", note="Compare synthetic source")
                doc, revised, new_md = service.get_document(doc["id"])
                self.assertEqual(doc["revision"], 1)
                self.assertIsNone(doc["approved"])
                self.assertEqual(revised["parent_sidecar_sha256"], old_side)
                self.assertEqual(revised["correction"]["method"], "layout_permutation")
                self.assertEqual([b["id"] for b in revised["blocks"]], order)
                self.assertEqual(md.read_bytes(), original)
                for b in revised["blocks"]:
                    self.assertEqual(b["bbox"], by_id[b["id"]]["bbox"])
                    self.assertEqual(b["original_range"], by_id[b["id"]]["original_range"])
                    lo, hi = b["markdown_range"]
                    self.assertEqual(new_md.read_text()[lo:hi], b["text"])
                self.assertEqual(service.review(doc["id"], 1, approve=True, reviewer="fixture",
                                                note="Synthetic source checked")["status"], "approved")
                self.assertFalse(db.exists())
            finally:
                service.close()

    def test_abstain_on_spanning_overlap_and_ltr(self):
        blocks = [{"id": str(i), "type": "paragraph", "text": text, "bbox": box}
                  for i, (text, box) in enumerate(zip(LEFT + RIGHT, [
                      (20, 20, 270, 40), (20, 60, 270, 80),
                      (330, 20, 600, 40), (330, 60, 600, 80)], strict=True))]
        self.assertEqual(suggest_rtl_page_order(blocks, 320), ["2", "3", "0", "1"])
        overlap = {"id": "4", "type": "table", "text": "wide", "bbox": (40, 30, 600, 70)}
        self.assertIsNone(suggest_rtl_page_order(blocks + [overlap], 320))
        self.assertIsNone(suggest_rtl_page_order([dict(b, text="English text only") for b in blocks], 320))
        with self.assertRaisesRegex(ValueError, "invalid_layout_candidate"):
            apply_layout_candidates([dict(b, page=1) for b in blocks],
                                    [{"page": 1, "ordered_ids": ["0", "1", "2", "2"]}])

    def test_unmapped_exclusion_retained_and_review_fail_closed(self):
        with TemporaryDirectory() as temp:
            root = Path(temp) / "factory"
            service = FactoryJobs(root, Path(temp) / "registry.sqlite3")
            original = root / "source.pdf"
            original.write_bytes(b"fixture")
            source = {"name": original.name, "sha256": digest(original)}
            fixture = ExtractedSource(original.name, source["sha256"], "pdf.v4:tables=1:ocr=none",
                (("page:1:block:1", "سلام جهان"), ("page:1:block:2", "\ufffd")),
                (("page:1:block:1", (1, 2, 30, 40)), ("page:1:block:2", (1, 50, 30, 60))))
            with patch("document_conversion.extract_source", return_value=fixture):
                md, side = convert_document(original, source)
            self.assertNotIn("\ufffd", md)
            excluded, = side["excluded_parts"]
            self.assertEqual(excluded["text"], "\ufffd")
            self.assertEqual(excluded["reason"], "unmapped_text")
            self.assertIn("pdf_unmapped_glyphs_require_review", side["warnings"])
            ident = "a" * 64
            folder = root / "docs" / ident
            folder.mkdir()
            (folder / "0.md").write_text(md)
            side["markdown_sha256"] = digest(folder / "0.md")
            write_json(folder / "0.json", side)
            write_json(folder / "doc.json", {"source": source, "stored": original.name, "revision": 0,
                       "sidecar_sha256": digest(folder / "0.json"), "status": "review_required", "approved": None})
            with self.assertRaisesRegex(ValueError, "unreadable_parts_correction_required"):
                service.review(ident, 0, reviewer="fixture", note="not a correction", approve=True)
            service.review(ident, 0, edited="سلام جهان\n\nمتن تصحیح‌شده", reviewer="fixture", note="fixture correction")
            self.assertEqual(service.review(ident, 1, reviewer="fixture", note="checked", approve=True)["status"], "approved")
            self.assertFalse(service.db.exists())
            service.close()
