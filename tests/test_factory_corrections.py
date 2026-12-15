"""Scientific PDF region correction: real geometry, injected/manual fixture edits."""
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

import pymupdf

from document_conversion import convert_document
from factory_corrections import correct_located_pdf, number_sequence, numeric_audit
from factory_jobs import FactoryJobs, digest, write_json


def sample(path):
    with pymupdf.open() as pdf:
        page = pdf.new_page(width=500, height=440)
        page.insert_text((55, 45), "Mass 42 kg")
        for x in (45, 170, 295, 420):
            page.draw_line((x, 65), (x, 155))
        for y in (65, 95, 125, 155):
            page.draw_line((45, y), (420, y))
        rows = [["Item", "Value", "Unit"], ["Mass", "42", "kg"], ["Rate", "1.25", ""]]
        for i, row in enumerate(rows):
            for j, text in enumerate(row):
                if text:
                    page.insert_text((55+j*125, 85+i*30), text, fontsize=12)
        page.insert_htmlbox(pymupdf.Rect(45,180,400,240), "<p>E = mc<sup>2</sup></p>")
        pdf.save(path)


class LocatedCorrectionTests(TestCase):
    def test_numeric_sequence_preserves_sign_separator_order_and_exponent(self):
        self.assertEqual(number_sequence("−۱۲٫۵٪ و ۱e-۳ و ۲/۳"), ["−12٫5٪", "1e-3", "2/3"])
        self.assertFalse(numeric_audit("۱۲", "12", False)["changed"])
        for a,b in (("12.5", "125"), ("12 5", "5 12"), ("-3", "3"), ("1e-3", "1e3")):
            with self.assertRaisesRegex(ValueError, "numeric_change_confirmation_required"):
                numeric_audit(a,b,False)
            self.assertTrue(numeric_audit(a,b,True)["changed"])


    def test_numeric_guard_spaced_sign_words_percent_super_subscript(self):
        for old, new in (
                ("− ۱۲٫۵", "۱۲٫۵"), ("منفی ۳", "مثبت ۳"),
                ("minus 7", "plus 7"), ("۱۲ ٪", "۱۲"),
                ("10⁻³", "10³"), ("H₂O", "H₃O"),
                ("x^{2}", "x_{2}"), ("a ± ۳", "a + ۳"),
                ("x²", "x2"), ("۳ ∓ ۲", "۳ ± ۲")):
            with self.subTest(old=old, new=new):
                with self.assertRaisesRegex(ValueError, "numeric_change_confirmation_required"):
                    numeric_audit(old, new, False)
                receipt = numeric_audit(old, new, True)
                self.assertEqual(receipt["schema"], "numeric-audit.v2")
                self.assertTrue(receipt["changed"] and receipt["confirmed"])
                self.assertNotEqual(receipt["before"]["sha256"], receipt["after"]["sha256"])
        self.assertFalse(numeric_audit("منفی ۱۲٫۵٪", "منفی 12٫5٪", False)["changed"])
        self.assertFalse(numeric_audit("x² و عدد ۴", "x² و مقدار 4", False)["changed"])

    def test_pdf_formula_notation_change_needs_confirmation(self):
        with TemporaryDirectory() as temp:
            path = Path(temp)/"paper.pdf"
            sample(path)
            _, side = convert_document(path, {"name":path.name,"sha256":digest(path)})
            formula, = [b for b in side["blocks"] if b["type"] == "formula"]
            # Use two reviewed revisions; same digit, different mathematical role.
            blocks, _, _ = correct_located_pdf(side, {"block_id":formula["id"],
                         "text":"$$x^{2}$$"}, True)
            reviewed = dict(side, blocks=blocks)
            patch = {"block_id":formula["id"], "text":"$$x_{2}$$"}
            with self.assertRaisesRegex(ValueError,"numeric_change_confirmation_required"):
                correct_located_pdf(reviewed,patch,False)
            revised, _, audit = correct_located_pdf(reviewed,patch,True)
            changed = next(b for b in revised if b["id"] == formula["id"])
            self.assertEqual(changed["bbox"],formula["bbox"])
            self.assertEqual(changed["native_text"],formula["native_text"])
            self.assertTrue(audit["numbers"]["changed"])

    def test_table_cell_and_formula_keep_source_and_shift_review_offsets(self):
        with TemporaryDirectory() as temp:
            path = Path(temp)/"paper.pdf"
            sample(path)
            _, side = convert_document(path, {"name":path.name,"sha256":digest(path)})
            table, = [b for b in side["blocks"] if b["type"] == "table"]
            formula, = [b for b in side["blocks"] if b["type"] == "formula"]
            value = next(c for c in table["cells"] if c["row"] == 2 and c["column"] == 2)
            patch = {"block_id":table["id"],"cell_part":value["part"],"text":"43.5"}
            with self.assertRaisesRegex(ValueError, "numeric_change_confirmation_required"):
                correct_located_pdf(side,patch,False)
            blocks, md, details = correct_located_pdf(side,patch,True)
            revised = next(b for b in blocks if b["id"] == table["id"])
            cell = next(c for c in revised["cells"] if c["part"] == value["part"])
            self.assertEqual(cell["bbox"],value["bbox"])
            self.assertEqual(cell["source_text"],value["text"])
            self.assertEqual(cell["source_range"],value["original_range"])
            self.assertIsNone(cell["original_range"])
            self.assertEqual(revised["rows"][1][1],"43.5")
            self.assertEqual(revised["rows"][2][1],table["rows"][2][1])
            self.assertEqual(revised["bbox"],table["bbox"])
            self.assertEqual(revised["source_text"],table["text"])
            lo,hi = revised["revision_range"]
            self.assertEqual(md[lo:hi],revised["text"])
            self.assertTrue(details["numbers"]["changed"])
            self.assertEqual(table["rows"][1][1].strip(),"42")
            # A second edit to a preceding block shifts Markdown offsets,
            # without changing the table's source bounds.
            earlier = next(b for b in blocks if b["type"] == "paragraph")
            second, md2, _ = correct_located_pdf(dict(side,blocks=blocks),
                {"block_id":earlier["id"],"text":"Mass 42 kg, corrected fixture heading"},False)
            revised2 = next(b for b in second if b["id"] == table["id"])
            lo2,hi2 = revised2["revision_range"]
            self.assertGreater(lo2,lo)
            self.assertEqual(md2[lo2:hi2],revised["text"])
            self.assertEqual(revised2["bbox"],table["bbox"])
            third, _, _ = correct_located_pdf(dict(side,blocks=second),
                {"block_id":formula["id"],"text":"$$E=mc^{3}$$"},True)
            fixed_formula = next(b for b in third if b["id"] == formula["id"])
            self.assertEqual(fixed_formula["native_text"],formula["native_text"])
            self.assertEqual(fixed_formula["bbox"],formula["bbox"])
            with self.assertRaisesRegex(ValueError,"located_region_not_found"):
                correct_located_pdf(side,dict(patch,cell_part="missing"),True)
            with self.assertRaisesRegex(ValueError,"invalid_located_correction"):
                correct_located_pdf(side,dict(patch,bbox=[0,0,1,1]),True)

    def test_noop_full_edit_and_partial_excluded_review_fail_closed(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)/"factory"
            service = FactoryJobs(root,Path(temp)/"registry.sqlite3")
            path = root/"paper.pdf"
            sample(path)
            source = {"name":path.name,"sha256":digest(path)}
            md,side = convert_document(path,source)
            side["warnings"].append("unreadable_parts_require_review")
            side["excluded_parts"] = [{"text":"\ufffd","part":"page:1:block:99"}]
            ident = "a"*64
            folder = root/"docs"/ident
            folder.mkdir()
            (folder/"0.md").write_text(md,encoding="utf-8")
            side["markdown_sha256"] = digest(folder/"0.md")
            write_json(folder/"0.json",side)
            write_json(folder/"doc.json",{"source":source,"stored":path.name,"revision":0,
                "sidecar_sha256":digest(folder/"0.json"),"status":"review_required","approved":None})
            with self.assertRaisesRegex(ValueError,"unchanged_correction"):
                service.review(ident,0,edited=md,reviewer="fixture",note="not a correction")
            block = next(b for b in side["blocks"] if b["type"] == "paragraph")
            with self.assertRaisesRegex(ValueError,"review_action_required"):
                service.review(ident,0,approve=True,block_patch={"block_id":block["id"],"text":"Mass 42 kg."},
                               reviewer="fixture",note="must not approve")
            service.review(ident,0,block_patch={"block_id":block["id"],"text":"Mass 42 kg, fixture."},
                           reviewer="fixture",note="fixture edit")
            with self.assertRaisesRegex(ValueError,"unreadable_parts_correction_required"):
                service.review(ident,1,approve=True,reviewer="fixture",note="excluded part not resolved")
            self.assertFalse(service.db.exists())
            service.close()

    def test_partial_scan_rejects_unrelated_edit_and_accepts_explicit_page(self):
        from io import BytesIO
        from test_factory_retrieval_modes import Encoder
        from knowledge_versions import move_active, search_active
        from factory_jobs import require_scan_transcription
        import numpy as np
        class WideEncoder(Encoder):
            max_seq_length=512
        with TemporaryDirectory() as temp:
            root=Path(temp)
            service=FactoryJobs(root/"factory",root/"registry.sqlite3",e5=root/"fixture",loader=WideEncoder)
            path=root/"mixed.pdf"
            with pymupdf.open() as pdf,pymupdf.open() as image:
                pdf.new_page().insert_text((40,60),"Native measurement: 42 kg")
                p=image.new_page()
                p.insert_text((40,60),"Missing scanned measurement: 999 kg")
                q=pdf.new_page()
                q.insert_image(q.rect,pixmap=p.get_pixmap())
                assert not q.get_text().strip()
                pdf.save(path)
            service.create_corpus("fixture","Fixture")
            job=service.new_upload("fixture")
            raw=path.read_bytes()
            service.upload(job["id"],path.name,len(raw),BytesIO(raw))
            service.start_conversion(job["id"])
            service.worker.join(timeout=60)
            converted=service.get(job["id"])
            self.assertEqual(converted["phase"],"converted",converted)
            ident,=converted["documents"]
            doc,side,md=service.get_document(ident)
            self.assertEqual(side["pages_without_text"],[2])
            with self.assertRaisesRegex(ValueError,"ocr_page_transcription_required"):
                service.review(ident,0,approve=True,reviewer="fixture",note="not enough")
            service.review(ident,0,edited=md.read_text().replace("Native measurement","Native measured value"),
                reviewer="fixture",note="page 1 only")
            with self.assertRaisesRegex(ValueError,"ocr_page_transcription_required"):
                service.review(ident,1,approve=True,reviewer="fixture",note="still incomplete")
            with self.assertRaisesRegex(ValueError,"ocr_page_transcription_required"):
                service.build("fixture","replace",[ident],None)
            self.assertFalse(service.db.exists())
            # Recreate an old unsafe staged draft in the disposable test only.
            from unittest.mock import patch
            from knowledge_versions import active_versions
            legacy_doc,legacy_side,legacy_md=service.get_document(ident)
            legacy_doc["approved"]={"sha256":legacy_doc["sidecar_sha256"],"reviewer":"legacy fixture"}
            write_json(legacy_md.parent/"doc.json",legacy_doc)
            with patch("factory_jobs.require_scan_transcription",lambda *_:None):
                legacy=service.build("fixture","replace",[ident],None)
                service.worker.join(timeout=60)
                legacy_state=service.get(legacy["id"])
                self.assertEqual(legacy_state["phase"],"staged",legacy_state)
            with self.assertRaisesRegex(ValueError,"ocr_page_transcription_required"):
                service.activation_guard(legacy_state["draft"]["id"],None,False)
            self.assertFalse(active_versions(service.db))
            pages=[{"page":2,"text":"Missing scanned measurement: 999 kg","attested":True}]
            for bad in ([],[dict(pages[0],page=1)],[dict(pages[0],attested=False)]):
                with self.assertRaisesRegex(ValueError,"scan_page_coverage_required"):
                    service.review(ident,1,scan_pages=bad,reviewer="fixture",note="fixture",confirm_numbers=True)
            with self.assertRaisesRegex(ValueError,"numeric_change_confirmation_required"):
                service.review(ident,1,scan_pages=pages,reviewer="fixture",note="fixture")
            service.review(ident,1,scan_pages=pages,reviewer="fixture",note="page 2 compared",confirm_numbers=True)
            doc,side,md=service.get_document(ident)
            require_scan_transcription(side,2,md.read_text())
            self.assertEqual(side["scan_coverage"]["pages"][0]["page"],2)
            approved=service.review(ident,2,approve=True,reviewer="fixture",note="both pages checked")
            self.assertTrue(approved["approved"])
            index=service.build("fixture","replace",[ident],None)
            service.worker.join(timeout=60)
            staged=service.get(index["id"])
            self.assertEqual(staged["phase"],"staged",staged)
            target=staged["draft"]["id"]
            service.activation_guard(target,None,False)
            move_active(service.db,target,None,lambda *_:"fixture only")
            version,hits=search_active(service.db,"fixture","999")
            self.assertEqual(version,target)
            witness=next(c for c,_ in hits if "999 kg" in c.quote)
            self.assertEqual(witness.part,"page:2:manual-transcription:review:2")
            self.assertIsNone(witness.part_bbox)
            self.assertEqual(md.read_text()[witness.start:witness.end],witness.quote)
            self.assertEqual(witness.sha256,digest(path))
            # Generic correction creates a new revision without coverage.
            with self.assertRaisesRegex(ValueError,"scan_base_edit_required"):
                service.review(ident,2,edited=md.read_text()+"\nExtra note.",reviewer="fixture",note="old appendix")
            service.review(ident,2,edited=md.read_text()[:side["scan_coverage"]["base_end"]]+"\nExtra note.",
                reviewer="fixture",note="new text")
            with self.assertRaisesRegex(ValueError,"ocr_page_transcription_required"):
                service.review(ident,3,approve=True,reviewer="fixture",note="old coverage invalid")
            service.close()
            reopened=FactoryJobs(root/"factory",root/"registry.sqlite3")
            try:
                self.assertEqual(search_active(reopened.db,"fixture","999")[0],target)
                reopened.activation_guard(target,None,False)
            finally:
                reopened.close()

    def test_partial_scan_old_generic_revision_fails_closed(self):
        from factory_jobs import require_scan_transcription
        base={"warnings":["ocr_review_required"],"pages_without_text":[2],"blocks":[]}
        for revision,method in ((0,None),(1,None),(1,"located_correction"),(2,"layout_permutation"),(1,"markdown_correction")):
            with self.subTest(revision=revision,method=method):
                with self.assertRaisesRegex(ValueError,"ocr_page_transcription_required"):
                    require_scan_transcription(dict(base,correction={"method":method}),revision)
        require_scan_transcription({"warnings":[]},0)
