"""Pure contract tests, no model downloads."""
from unittest import TestCase
from dataclasses import replace
from qa_span import SpanProposal,best_span,select_proposal,source_range
from local_rag import Chunk


class QASpanTests(TestCase):
    def test_title_and_question_cannot_be_answer(self):
        # CLS, question, SEP, title, source tokens, SEP.
        p=best_span("منفی ۴٫۲ درجه",[(0,0),(0,3),(0,0),(0,4),(5,9),(10,13),(14,18),(0,0)],
                    [None,0,None,1,1,1,1,None],[4,100,0,100,9,2,1,0],[4,100,0,100,1,9,1,0],
                    context_sequence=1,cls_index=0,prefix_length=5)
        self.assertEqual(p.text,"منفی ۴٫۲")
        self.assertEqual((p.start,p.end,p.margin),(0,8,10))
        c=Chunk("id","source.md","a"*64,1,30,30+len("منفی ۴٫۲ درجه"),"منفی ۴٫۲ درجه")
        self.assertEqual(source_range(c,p),(30,38))
        with self.assertRaisesRegex(ValueError,"qa_span_not_in_witness"):
            source_range(c,replace(p,text="۴٫۲"))
        self.assertIsNone(select_proposal([p],10))
        self.assertEqual(select_proposal([None,p],0),(1,p))
        self.assertIsNone(select_proposal([p],None))

    def test_no_context_invalid_and_bounded(self):
        self.assertIsNone(best_span("abc",[(0,0),(0,3)],[None,0],[0,9],[0,9],
                         context_sequence=1,cls_index=0))
        with self.assertRaisesRegex(ValueError,"invalid_qa_logits"):
            best_span("x",[(0,0),(0,1)],[None,1],[0,float("nan")],[0,2],
                      context_sequence=1,cls_index=0)
        p=best_span("abc",[(0,0),(0,1),(1,2),(2,3)],[None,1,1,1],[0,8,1,1],[0,1,1,8],
                    context_sequence=1,cls_index=0,max_answer_tokens=1)
        self.assertEqual(p.text,"a")
        self.assertEqual(p.margin,9)
