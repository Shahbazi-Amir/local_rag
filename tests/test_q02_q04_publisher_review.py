"""Fixed qrel and citation checks; no network or models."""
from unittest import TestCase
from q02_q04_article_review import canonical,fact_matches,split_reference,citation_exact

class PublisherReviewTests(TestCase):
    def test_numeric_boundary_and_anchor(self):
        c={"source":1,"number":"0/46","anchor":"اندازه اثر"}
        self.assertTrue(fact_matches("اندازه اثر ۰/۴۶",c))
        for s in ("اندازه اثر 10/46","اندازه اثر 0/460","اندازه اثر 0.46","نمونه 0/46"):
            self.assertFalse(fact_matches(s,c),s)
        self.assertEqual(canonical("۱۲\u200c۳"),"12 3")
        self.assertEqual(" ".join(split_reference("One 0.46. Two.")),"One 0.46. Two.")

    def test_source_locator_and_exact_quote(self):
        docs={"a.md":{"document":{"source":{"sha256":"a"*64}},"sidecar":{"blocks":[
            {"part":"line:4","original_range":[10,16],"text":"abcdef"}]}}}
        cite={"source":"a.md","sha256":"a"*64,"part":"line:4","part_bbox":None,"line":1,"start":11,"end":14,"quote":"bcd"}
        self.assertTrue(citation_exact(cite,docs))
        for wrong in (dict(cite,sha256="b"*64),dict(cite,part="line:1"),dict(cite,start=9),dict(cite,quote="bce")):
            self.assertFalse(citation_exact(wrong,docs))
