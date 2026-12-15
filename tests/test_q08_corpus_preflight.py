from unittest import TestCase
from pathlib import Path
from tempfile import TemporaryDirectory
from hashlib import sha256
import sys
import pymupdf
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"packaging"))
from q08_corpus_preflight import preflight

class CorpusPreflightTests(TestCase):
    def test_disjoint_attested_inputs_and_reject_tamper(self):
        with TemporaryDirectory() as work:
            folder=Path(work)
            rows=[]
            for g in ("A","B"):
                path=folder/f"{g}.pdf"
                with pymupdf.open() as pdf:
                    page=pdf.new_page()
                    page.insert_text((40,60),f"Authored test fixture {g}, not a paper")
                    pdf.save(path)
                raw=path.read_bytes()
                rows.append(dict(group=g,doi=f"10.9999/fixture-{g}",filename=path.name,
                    sha256=sha256(raw).hexdigest(),bytes=len(raw),pages=1,
                    source_url="https://example.invalid/fixture",license="CC-BY-4.0",
                    license_url="https://creativecommons.org/licenses/by/4.0/",review_reference="synthetic test",
                    full_article_attested=True))
            result=preflight(rows,folder,per_group=1)
            self.assertEqual(result["groups"]["A"]["articles"],1)
            self.assertFalse(result["scientific_acceptance"])
            with self.assertRaisesRegex(ValueError,"requires_two_complete_groups"):
                preflight(rows,folder)
            for key,value,reason in (
                ("doi",rows[0]["doi"],"duplicate_article_identity"),
                ("sha256",rows[0]["sha256"],"duplicate_article_identity"),
                ("full_article_attested",False,"article_review_missing"),
                ("license","UNKNOWN","license_or_source_not_eligible"),
                ("license_url","https://example.invalid/license","license_or_source_not_eligible"),
                ("license_url","https://creativecommons.org/licenses/by-sa/4.0/","license_or_source_not_eligible"),
                ("filename","../escape.pdf","invalid_article_identity"),
                ("pages",2,"article_pdf_structure_mismatch")):
                with self.subTest(key=key):
                    with self.assertRaisesRegex(ValueError,reason):
                        preflight([rows[0],dict(rows[1],**{key:value})],folder,per_group=1)
            (folder/"B.pdf").write_bytes(b"x"*rows[1]["bytes"])
            with self.assertRaisesRegex(ValueError,"article_sha_mismatch"):
                preflight(rows,folder,per_group=1)
