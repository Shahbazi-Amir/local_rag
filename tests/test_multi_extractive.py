from dataclasses import replace
from unittest import TestCase
from unittest.mock import patch

from generation import GenerationError, GenerationRequest, LocalMultiExtractive, adapt_multi_pilot, validate_result_evidence
from generation_context import select_local_context
from local_rag import Chunk, evidence_labels, render_evidence_prompt
from test_table_context import make, Budget


class MultiExtractiveTests(TestCase):
    def test_exact_two_claims_and_invalid_label(self):
        a=Chunk("a","a.txt","a"*64,1,0,2,"۱۲")
        b=Chunk("b","b.txt","b"*64,1,0,2,"۳۴")
        req=GenerationRequest("دو مقدار؟",(a,b),30,16)
        with patch("local_rag.select_evidence",return_value="1,2") as selector:
            got=adapt_multi_pilot(object(),"fixture").generate(req)
            self.assertTrue(selector.call_args.kwargs["multi"])
        self.assertEqual([c.text for c in got.claims],["۱۲","۳۴"])
        self.assertEqual([c.citations for c in got.claims],[(a,),(b,)])
        self.assertIs(validate_result_evidence(got,req.evidence),got)
        for label in ("2,1","1,1","3","NONE,1"):
            with patch("local_rag.select_evidence",return_value=label):
                with self.assertRaises(GenerationError):
                    adapt_multi_pilot(object(),"fixture").generate(req)
        for ids in (("a","a"),("b","fake"),("a","b","a","b")):
            with self.assertRaises(GenerationError):
                LocalMultiExtractive("fixture",lambda _:ids).generate(req)
        self.assertEqual(LocalMultiExtractive("fixture",lambda _:()).generate(req).status,"no_evidence")
        self.assertEqual(evidence_labels(2,multi=True),["NONE","1","2","1,2"])

    def test_linked_header_and_budget(self):
        header,first,second=make()
        q="دو مقدار؟"
        prompt=render_evidence_prompt(q,[(header,0),(first,0),(second,0)],multi=True)
        count=len(prompt.encode().split())
        fitted=select_local_context(Budget(count+16),q,(first,second,header),multi=True)
        self.assertEqual(fitted.request.evidence,(header,first,second))
        self.assertEqual(fitted.request.max_output_tokens,16)
        result=LocalMultiExtractive("fixture",lambda _:(first.id,second.id)).generate(fitted.request)
        self.assertEqual([c.citations for c in result.claims],[(first,header),(second,header)])
        self.assertIs(validate_result_evidence(result,fitted.request.evidence),result)
        self.assertEqual(LocalMultiExtractive("fixture",lambda _:(first.id,header.id)).generate(fitted.request).status,"no_evidence")
        self.assertLessEqual(fitted.prompt_tokens+16,count+16)
        smaller=select_local_context(Budget(count+15),q,(first,second,header),multi=True)
        self.assertNotEqual(smaller.request.evidence,fitted.request.evidence)
