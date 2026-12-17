"""Regression: pinned gap selection and exclusion. No network/real document QC."""
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

import pymupdf
import q08_publisher_scale as scale


class FakePDF:
    needs_pass=False
    def __enter__(self): return self
    def __exit__(self,*args): return False
    def __len__(self): return 3
    def __iter__(self): return iter([self]*3)
    def get_text(self): return "فارسی"*30


class SupplementTests(unittest.TestCase):
    def setUp(self):
        self.baseline,self.previous,self.candidates=scale.supplement_plan()

    def test_frozen_plan(self):
        self.assertEqual(len(self.previous),165)
        self.assertEqual(len(self.candidates),90)
        self.assertTrue(all(x["volume"]==48 for x in self.candidates[:41]))
        self.assertEqual(scale.SUPPLEMENT_TARGETS,{"A":35,"B":0})
        self.assertEqual(len(scale.prior_pins()),20)

    def test_manifest_distinct_and_unattested(self):
        m=scale.cumulative_manifest(self.previous,[])
        self.assertEqual(len(m),165)
        self.assertTrue(all(x["review_reference"] is None and not x["full_article_attested"] for x in m))
        with self.assertRaises(AssertionError):
            scale.cumulative_manifest(self.previous,[self.previous[0]])
        with self.assertRaises(AssertionError):
            scale.cumulative_manifest([],[{**self.previous[0],"full_article_attested":True}])

    def test_plan_rejects_tampered_pins(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"baseline.json"
            self.baseline["conversion_pins"][0]["sha256"]="0"*64
            p.write_text(json.dumps(self.baseline))
            with patch.object(scale,"BASELINE",p), self.assertRaises(AssertionError):
                scale.supplement_plan()

    def exercise(self,duplicate=False,rate_limited=False,timeout_at=()):
        first=self.candidates[0]["slug"]
        second=self.candidates[1]["slug"]
        requests=[]
        def fetch(url,limit):
            requests.append(url)
            if len(requests) in timeout_at:
                raise TimeoutError("publisher timed out")
            if rate_limited:
                raise HTTPError(url,429,"rate limited",None,None)
            return ("%PDF-"+url).encode()
        def fake_metadata(raw,slug,volume,issue):
            doi=self.previous[0]["doi"] if duplicate and slug==first else "10.34172/mj.synthetic."+slug.removeprefix("mj-")
            return {"doi":doi,"source_url":scale.BASE+"/fa/Article/"+slug,
                    "pdf_url":scale.BASE+"/PDF/"+slug+".pdf","volume":volume,"issue":issue,
                    "first_page":1,"last_page":3,"pages":3,"license":"CC-BY-4.0","license_url":scale.LICENSE,
                    "publisher_html_sha256":scale.digest(raw)}
        real_digest=scale.digest
        def fake_digest(raw):
            if duplicate and raw.endswith(("/PDF/"+second+".pdf").encode()):
                return self.previous[0]["sha256"]
            return real_digest(raw)
        with tempfile.TemporaryDirectory() as d:
            work=Path(d)
            with patch.object(scale,"fetch",fetch),patch.object(scale,"article_metadata",fake_metadata),patch.object(scale,"digest",fake_digest),patch.object(pymupdf,"open",return_value=FakePDF()),contextlib.redirect_stdout(io.StringIO()):
                scale.acquire(work,supplement=True)
            result=json.loads((work/"acquisition.json").read_text())
            self.assertEqual(len(list((work/"papers").iterdir())),result["accepted"]["A"])
        return result,requests

    def test_target_only_without_prior_replay(self):
        result,requests=self.exercise()
        self.assertEqual(result["accepted"],{"A":35,"B":0})
        self.assertEqual(len(requests),70)
        self.assertEqual(result["prior_pilot_pins_verified"],0)
        self.assertEqual(result["new_distinct_pdfs"],35)
        self.assertFalse(any("/Archive/" in u for u in requests))
        self.assertEqual(len(scale.cumulative_manifest(self.previous,result["rows"])),200)

    def test_rejects_prior_doi_and_pdf_hash(self):
        result,requests=self.exercise(duplicate=True)
        self.assertEqual(result["accepted"],{"A":35,"B":0})
        self.assertEqual([r["reason"] for r in result["rows"][:2]],["duplicate_doi","invalid_or_duplicate_pdf"])
        self.assertEqual(len(result["rows"]),37)

    def test_stops_after_two_consecutive_transport_failures(self):
        result,requests=self.exercise(timeout_at=(1,2))
        self.assertEqual(len(requests),2)
        self.assertEqual(result["accepted"],{"A":0,"B":0})
        self.assertEqual(result["stop_reason"],"publisher_transport_unavailable")
        self.assertEqual(result["consecutive_transport_failures"],2)
        self.assertEqual([r["failure_stage"] for r in result["rows"]],["article_metadata"]*2)

    def test_successful_candidate_resets_transport_failure_streak(self):
        result,requests=self.exercise(timeout_at=(1,4))
        self.assertEqual(result["accepted"],{"A":35,"B":0})
        self.assertIsNone(result["stop_reason"])
        self.assertEqual(result["consecutive_transport_failures"],0)

    def test_stops_on_rate_limit(self):
        result,requests=self.exercise(rate_limited=True)
        self.assertEqual(len(requests),1)
        self.assertEqual(result["accepted"],{"A":0,"B":0})
        self.assertEqual(result["stop_reason"],"publisher_HTTP_429")


if __name__=="__main__":
    unittest.main()
