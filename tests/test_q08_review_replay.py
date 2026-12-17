"""Frozen real metadata plus actual model-free Factory replay on an authored PDF.
No publisher requests or scientific review in this test.
"""
import copy
import json
from pathlib import Path
import tempfile
import unittest
from urllib.error import HTTPError

import pymupdf
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "packaging"))
import q08_review_replay as replay


class ReviewReplayTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.papers = self.root / "papers"
        self.papers.mkdir()
        with pymupdf.open() as pdf:
            for n in range(3):
                p = pdf.new_page()
                p.insert_text((60, 80), "Authored review fixture, page " + str(n + 1))
            self.raw = pdf.tobytes()
        self.row = dict(status="publisher_pdf_verified", group="A", doi="10.34172/mj.fixture.1",
                        slug="mj-123", filename="mj-123.pdf", sha256=replay.digest(self.raw),
                        bytes=len(self.raw), pages=3, first_page=1, last_page=3,
                        volume=44, issue=1, license="CC-BY-4.0",
                        license_url="https://creativecommons.org/licenses/by/4.0/",
                        source_url="https://mj.tbzmed.ac.ir/fa/Article/mj-123",
                        pdf_url="https://mj.tbzmed.ac.ir/PDF/fixture.pdf",
                        publisher_html_sha256="b"*64,
                        full_article_attested=False, review_reference=None)
        pin = {k:self.row[k] for k in replay.PIN_FIELDS}
        pin.update(scientific_review="NOT_REVIEWED", build_denied="document_not_approved",
                   markdown_sha256="c"*64, sidecar_sha256="d"*64)
        self.data = {"schema": "q08-scale-baseline.v1", "review_queue_fields": replay.QUEUE_FIELDS,
                     "rows":[self.row], "conversion_pins":[pin],
                     "review_queues":[{"sha256":self.row["sha256"],
                                       "pages":[[1, 1, 0, 0, False, False],
                                                [2, 1, 0, 0, True, False],
                                                [3, 1, 0, 0, False, False]]}]}
        self.selected = replay.select(replay.catalog(self.data), [self.row["doi"]])
        self.cached = self.papers / self.row["filename"]

    def test_existing_real_catalog_and_plan(self):
        items = replay.frozen_catalog()
        self.assertEqual(len(items), 165)
        selected = replay.select(items, ["10.34172/mj.2022.015"])
        self.assertEqual(replay.plan(selected)[0]["repair_pages"], [5])
        self.assertEqual(replay.plan(selected)[0]["all_pages"], "NOT_REVIEWED")

    def test_mismatch_and_duplicates_rejected(self):
        for mutate in (
            lambda d: d["conversion_pins"][0].update(pages=4),
            lambda d: d["review_queues"][0]["pages"][1].__setitem__(0, 1),
            lambda d: d["rows"][0].update(full_article_attested=True),
            lambda d: d["rows"][0].update(pdf_url="https://example.invalid/PDF/fixture.pdf"),
        ):
            data = copy.deepcopy(self.data)
            mutate(data)
            with self.assertRaises(ValueError):
                replay.catalog(data)
        with self.assertRaises(ValueError):
            replay.select(replay.catalog(self.data), [self.row["doi"]]*2)

    def test_acquire_exact_then_cached_no_refetch(self):
        calls = []
        def fetch(url, limit):
            calls.append(url)
            return self.raw if url == self.row["pdf_url"] else b"fixture landing page"
        def metadata(*args):
            return self.row
        observed = replay.acquire(self.selected, self.papers, fetch=fetch, metadata=metadata)
        self.assertEqual(observed[0]["status"], "reacquired_exact")
        self.assertEqual(self.cached.read_bytes(), self.raw)
        observed = replay.acquire(self.selected, self.papers, fetch=fetch, metadata=metadata)
        self.assertEqual(observed[0]["status"], "cached_exact")
        self.assertEqual(calls, [self.row["source_url"], self.row["pdf_url"]])

    def test_changed_pdf_and_rate_limit_no_cache(self):
        def changed(url, limit):
            return b"not original"
        with self.assertRaisesRegex(ValueError, "original_pin_mismatch"):
            replay.acquire(self.selected, self.papers, fetch=changed, metadata=lambda *a:self.row)
        self.assertFalse(self.cached.exists())
        def stopped(url, limit):
            raise HTTPError(url,429,"rate limited",None,None)
        with self.assertRaises(HTTPError):
            replay.acquire(self.selected, self.papers, fetch=stopped, metadata=lambda *a:self.row)
        self.assertFalse(self.cached.exists())

    def test_real_factory_replay_and_refuse_changed_input(self):
        work = self.root / "review"
        self.cached.write_bytes(b"bad")
        with self.assertRaises(ValueError):
            replay.stage(self.selected, self.papers, work)
        self.assertFalse(work.exists())
        self.cached.write_bytes(self.raw)
        result = replay.stage(self.selected, self.papers, work)
        self.assertTrue(result["reopened"])
        self.assertEqual(json.loads((work / "q08-replay-receipt.json").read_text()),result)
        self.assertFalse(result["index_created"])
        self.assertFalse(result["model_loaded"])
        self.assertEqual(result["results"][0]["preview_page"], 2)
        self.assertFalse(result["results"][0]["markdown_pin_match"])
        self.assertIn(result["results"][0]["build_denial"], replay.DENIALS)
        self.assertEqual(result["results"][0]["scientific_review"], "NOT_REVIEWED")
        with self.assertRaisesRegex(ValueError, "fresh_workspace_required"):
            replay.stage(self.selected, self.papers, work)
        self.assertFalse((work / "registry.sqlite3").exists())


if __name__ == "__main__":
    unittest.main()
