"""Contract tests for the alternate public publisher; mocked transport only."""
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

import q08_alternate_publisher as alt

CARD = """<div class="obj_article_summary">
<h3 class="title"><a href="/index.php/mj/article/view/83">Authored fixture</a></h3>
<div class="pages">۸۱ - ۸۸</div>
<a href="https://doi.org/10.58342/ghalibMj.V.2.I.2.8">DOI</a>
<ul class="galleys_links"><li><a href="/index.php/mj/article/view/83/78">PDF (فارسی)</a></li></ul></div>"""
ARTICLE = """<html><head>
<meta name="citation_doi" content="10.58342/ghalibMj.V.2.I.2.8">
<meta name="citation_volume" content="2"><meta name="citation_issue" content="2">
<meta name="citation_firstpage" content="81"><meta name="citation_lastpage" content="88">
<meta name="citation_pdf_url" content="https://mj.ghalib.edu.af/index.php/mj/article/download/83/78/246">
</head><body><div class="item copyright"><a href="https://creativecommons.org/licenses/by/4.0/">CC BY</a></div>
<div class="citation_display">Example. 2025;2(2):81-8.</div></body></html>"""


class AlternativePublisherTests(unittest.TestCase):
    def candidate(self):
        found,cards,rejected=alt.issue_candidates(CARD.encode(),2,2,5)
        self.assertEqual(cards,1)
        self.assertEqual(rejected,{})
        self.assertEqual(len(found),1)
        return found[0]

    def test_exact_issue_doi_range_and_article_license(self):
        row=alt.article_metadata(ARTICLE.encode(),self.candidate())
        self.assertEqual((row["first_page"],row["last_page"],row["pages"]),(81,88,8))
        self.assertEqual(row["doi"],"10.58342/ghalibmj.v.2.i.2.8")
        self.assertEqual(row["license"],"CC-BY-4.0")
        self.assertTrue(row["pdf_url"].endswith("/83/78/246"))
        # OJS abbreviated pages are checked against the issue's full span.
        fallback=ARTICLE.replace('<meta name="citation_firstpage" content="81"><meta name="citation_lastpage" content="88">','')
        self.assertEqual(alt.article_metadata(fallback.encode(),self.candidate())["pages"],8)

    def test_range_wrong_identity_and_license_fail_closed(self):
        for changed in (
            ARTICLE.replace('content="88"','content="89"'),
            ARTICLE.replace('by/4.0','by-nc/4.0'),
            ARTICLE.replace('/83/78/246','/99/78/246'),
            ARTICLE.replace('V.2.I.2.8','V.2.I.1.8'),
            ARTICLE.replace('https://mj.ghalib.edu.af','https://other.invalid'),
        ):
            with self.assertRaises(ValueError):
                alt.article_metadata(changed.encode(),self.candidate())
        for changed in (
            CARD.replace('۸۱ - ۸۸','۸۸ - ۸۱'),
            CARD.replace('V.2.I.2.8','V.2.I.1.8'),
            CARD.replace('PDF (فارسی)','PDF (English)'),
        ):
            self.assertEqual(alt.issue_candidates(changed.encode(),2,2,5)[0],[])

    def test_viewer_accepts_only_same_article_download(self):
        candidate=self.candidate()
        row={**candidate,"pdf_url":alt.BASE+"/article/view/83/78"}
        viewer=b'<html><a href="/index.php/mj/article/download/83/78/246">Download</a></html>'
        with patch.object(alt,"fetch",side_effect=[viewer,b"%PDF-fixture"]):
            raw,url=alt.pdf_bytes(row,10000)
            self.assertEqual(raw,b"%PDF-fixture")
            self.assertTrue(url.endswith("/83/78/246"))
        bad=viewer.replace(b"/83/78/",b"/88/78/")
        with patch.object(alt,"fetch",return_value=bad), self.assertRaises(ValueError):
            alt.pdf_bytes(row,10000)

    def test_candidate_acquisition_validates_pdf_and_does_not_fetch_old_papers(self):
        class FakePDF:
            is_pdf=True
            needs_pass=False
            def __enter__(self): return self
            def __exit__(self,*args): return False
            def __len__(self): return 8
            def __iter__(self): return iter([self]*8)
            def get_text(self): return "فارسی"*30
        for page_mismatch in (False,True):
            with tempfile.TemporaryDirectory() as path:
                calls=[]
                def fetch(url,limit):
                    calls.append(url)
                    if url.endswith("/issue/view/5"): return CARD.encode()
                    if "/article/view/83" in url: return ARTICLE.encode()
                    return b"%PDF-authored-fixture"
                doc=FakePDF()
                if page_mismatch:
                    class WrongPDF(FakePDF):
                        def __len__(self): return 7
                    doc=WrongPDF()
                with patch.object(alt,"ISSUES",((2,2,5),)),patch.object(alt,"fetch",fetch),patch.object(alt.pymupdf,"open",return_value=doc),contextlib.redirect_stdout(io.StringIO()):
                    alt.acquire(Path(path))
                receipt=json.loads((Path(path)/"acquisition.json").read_text())
                self.assertEqual(receipt["accepted"],{"A":0 if page_mismatch else 1,"B":0})
                self.assertEqual(len(calls),3)
                self.assertTrue(all("ghalib.edu.af" in u for u in calls))
                self.assertEqual(len(list((Path(path)/"papers").iterdir())),0 if page_mismatch else 1)
                if page_mismatch:
                    self.assertEqual(receipt["rows"][0]["reason"],"pdf_page_count_mismatch")

    def test_outage_and_rate_limit_no_replay(self):
        for failure,expected,count in (
            (TimeoutError("timeout"),"publisher_transport_unavailable",2),
            (HTTPError(alt.BASE,429,"rate limited",None,None),"publisher_HTTP_429",1),
        ):
            with tempfile.TemporaryDirectory() as path:
                calls=[]
                def fetch(url,limit):
                    calls.append(url); raise failure
                with patch.object(alt,"fetch",fetch),contextlib.redirect_stdout(io.StringIO()):
                    alt.acquire(Path(path))
                receipt=json.loads((Path(path)/"acquisition.json").read_text())
                self.assertEqual(receipt["accepted"],{"A":0,"B":0})
                self.assertEqual(receipt["stop_reason"],expected)
                self.assertEqual(len(calls),count)
                self.assertEqual(list((Path(path)/"papers").iterdir()),[])

    def test_alternate_manifest_rejects_duplicate_and_unapproved_scope(self):
        baseline,previous,_=alt.scale.supplement_plan()
        row={**alt.article_metadata(ARTICLE.encode(),self.candidate()),"filename":"ghalib-mj-83.pdf",
             "bytes":1200,"sha256":"a"*64,"full_article_attested":False,"review_reference":None,
             "persian_text_signal_pages":4}
        acq={"publisher":alt.SOURCE,"target_counts":{"A":35,"B":0},"baseline_run":baseline["run_id"],
             "accepted":{"A":1,"B":0}}
        alt.validate_rows(acq,[row],baseline,previous)
        for changed in ({**row,"sha256":previous[0]["sha256"]},{**row,"group":"B"},
                        {**row,"pages":9},{**row,"full_article_attested":True},
                        {**row,"pdf_url":alt.BASE+"/article/download/99/78/246"}):
            with self.assertRaises(ValueError):
                alt.validate_rows(acq,[changed],baseline,previous)


if __name__=="__main__":
    unittest.main()
