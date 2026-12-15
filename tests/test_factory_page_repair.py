"""Real PDF glyph mismatch, full-page review, guarded staging and exact locator."""
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from copy import deepcopy
import pymupdf
from factory_jobs import FactoryJobs, digest, require_scan_transcription
from test_factory_retrieval_modes import Encoder
from knowledge_versions import move_active, search_active


def make_digit_risk_pdf(path):
    font=pymupdf.Font("helv")
    with pymupdf.open() as pdf:
        pdf.new_page().insert_text((40,60),"untouched measurement")
        page=pdf.new_page()
        xref=page.insert_font(fontname="AuditFont",fontbuffer=font.buffer)
        page.insert_text((40,60),"1234567890",fontname="AuditFont")
        ref=int(pdf.xref_get_key(xref,"ToUnicode")[1].split()[0])
        header=b"/CIDInit /ProcSet findresource begin\n12 dict begin\nbegincmap\n/CIDSystemInfo <</Registry(Adobe)/Ordering(UCS)/Supplement 0>> def\n/CMapName /Adobe-Identity-UCS def\n/CMapType 2 def\n1 begincodespacerange\n<0000> <FFFF>\nendcodespacerange\n10 beginbfchar\n"
        body=b"".join(f"<{font.has_glyph(cp,fallback=False):04X}> <{(49 if cp==54 else cp):04X}>\n".encode() for cp in range(48,58))
        pdf.update_stream(ref,header+body+b"endbfchar\nendcmap\nCMapName currentdict /CMap defineresource pop\nend\nend\n")
        pdf.save(path)


class WideEncoder(Encoder):
    max_seq_length=512


class PageRepairTests(TestCase):
    def test_real_pdf_repair_replaces_only_flagged_page(self):
        with TemporaryDirectory() as temp:
            root=Path(temp)
            path=root/"broken.pdf"
            make_digit_risk_pdf(path)
            service=FactoryJobs(root/"factory",root/"db.sqlite3",e5=root/"fixture",loader=WideEncoder)
            try:
                service.create_corpus("fixture","Fixture")
                job=service.new_upload("fixture")
                raw=path.read_bytes()
                service.upload(job["id"],path.name,len(raw),BytesIO(raw))
                service.start_conversion(job["id"])
                service.worker.join(timeout=60)
                state=service.get(job["id"])
                self.assertEqual(state["phase"],"converted",state)
                ident,=state["documents"]
                doc,side,md=service.get_document(ident)
                self.assertIn("pdf_digit_mapping_review_required",side["warnings"])
                self.assertEqual(side["repair_required_pages"],[2])
                self.assertIn("1234517890",md.read_text())
                native=next(b for b in side["blocks"] if b["page"]==1)
                for kwargs in ({"approve":True},{"edited":"generic edit"},{"repair_pages":[]},
                               {"repair_pages":[{"page":1,"text":"incorrect page","attested":True}]}):
                    with self.assertRaisesRegex(ValueError,"pdf_page_repair_required"):
                        service.review(ident,0,reviewer="fixture",note="fixture",**kwargs)
                with self.assertRaisesRegex(ValueError,"pdf_page_repair_required"):
                    service.build("fixture","replace",[ident],None)
                pages=[{"page":2,"text":"1234567890","attested":True}]
                with self.assertRaisesRegex(ValueError,"numeric_change_confirmation_required"):
                    service.review(ident,0,reviewer="fixture",note="fixture",repair_pages=pages)
                service.review(ident,0,reviewer="fixture",note="compared authored original",
                               repair_pages=pages,confirm_numbers=True)
                doc,side,md=service.get_document(ident)
                require_scan_transcription(side,1,md.read_text())
                self.assertNotIn("1234517890",md.read_text())
                self.assertEqual(next(b for b in side["blocks"] if b["page"]==1),native)
                tampered=deepcopy(side)
                tampered["page_repair_coverage"]["pages"]=[]
                with self.assertRaisesRegex(ValueError,"pdf_page_repair_required"):
                    require_scan_transcription(tampered,1,md.read_text())
                page_two=deepcopy(next(b for b in side["blocks"] if b["page"]==2))
                prior_md=md
                prior_sha=digest(md)
                for pages in ([{"page":3,"text":"not a real page","attested":True}],
                              [{"page":1,"text":"untouched measurement","attested":False}],
                              [{"page":1,"text":"untouched measurement","attested":True}]*2):
                    with self.assertRaisesRegex(ValueError,"pdf_page_repair_required"):
                        service.review(ident,1,reviewer="fixture",note="invalid",repair_pages=pages)
                service.review(ident,1,reviewer="fixture",note="compared additional actual page",
                               repair_pages=[{"page":1,"text":"untouched measurement","attested":True}])
                doc,side,md=service.get_document(ident)
                self.assertEqual(side["repair_required_pages"],[1,2])
                self.assertEqual(side["correction"]["submitted_pages"],[1])
                self.assertEqual(side["correction"]["carried_pages"],[2])
                self.assertEqual(next(b for b in side["blocks"] if b["page"]==2)["id"],page_two["id"])
                self.assertEqual(next(b for b in side["blocks"] if b["page"]==2)["text"],page_two["text"])
                self.assertEqual(digest(prior_md),prior_sha)
                require_scan_transcription(side,2,md.read_text())
                tampered=deepcopy(side)
                tampered["repair_required_pages"]=[1]
                with self.assertRaisesRegex(ValueError,"pdf_page_repair_required"):
                    require_scan_transcription(tampered,2,md.read_text())
                service.review(ident,2,reviewer="fixture",note="fixture only",approve=True)
                build=service.build("fixture","replace",[ident],None)
                service.worker.join(timeout=60)
                state=service.get(build["id"])
                self.assertEqual(state["phase"],"staged",state)
                target=state["draft"]["id"]
                service.activation_guard(target,None,False)
                move_active(service.db,target,None,lambda *_:"fixture only")
                _,hits=search_active(service.db,"fixture","1234567890")
                witness=next(c for c,_ in hits if "1234567890" in c.quote)
                self.assertEqual(witness.part,"page:2:manual-transcription:block:1:review:2")
                self.assertIsNone(witness.part_bbox)
                self.assertEqual(md.read_text()[witness.start:witness.end],witness.quote)
                self.assertEqual(witness.sha256,digest(path))
            finally:
                service.close()

