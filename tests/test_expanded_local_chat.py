"""Expanded local candidate pool: exact active snapshot, context and history."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from factory_jobs import FactoryJobs
from factory_q03_cloud import upload,activate
from test_factory_retrieval_modes import Encoder
from test_table_context import Budget
from knowledge_chat import local_backend,chat_turn,chat_history,local_candidate_limit
from knowledge_versions import search_active
from chat_http import _render


class WideEncoder(Encoder):
    max_seq_length=512


class ExpandedLocalChatTests(TestCase):
    def test_expanded_candidate_nine_and_default_five(self):
        with TemporaryDirectory() as temp:
            root=Path(temp)
            service=FactoryJobs(root/"factory",root/"db.sqlite3",e5=root/"fixture",loader=WideEncoder)
            try:
                service.create_corpus("lab","Fixture")
                items={f"distractor-{i}.txt":"مشترک مشترک مشترک" for i in range(8)}
                items["target.txt"]="مشترک اندازه نهایی نمونه برابر 7654 است."
                docs=upload(service,"lab",items)
                version,_,_=activate(service,"lab",docs,None)
                q="مشترک"
                v,hits=search_active(service.db,"lab",q,9)
                self.assertEqual(v,version)
                self.assertEqual(hits[-1][0].source,"target.txt")
                gold=hits[-1][0]
                contexts=[]
                def select(_llm,_q,candidates):
                    contexts.append(tuple(c.id for c,_ in candidates))
                    return next((str(i) for i,(c,_) in enumerate(candidates,1) if c.id==gold.id),"NONE")
                with patch("local_rag.select_evidence",side_effect=select):
                    before=chat_turn(service.db,"lab",q,local_backend(Budget(2048),"fixture"))
                    after=chat_turn(service.db,"lab",q,local_backend(Budget(2048),"fixture",candidate_limit=9))
                self.assertEqual(before["result"]["status"],"no_evidence")
                self.assertNotIn("retrieval_profile",before)
                self.assertEqual(after["version_id"],version)
                self.assertEqual(after["retrieval_profile"],{"policy":"expanded-context.dev1","mode":"sparse","candidate_limit":9})
                self.assertEqual(after["result"]["status"],"answered")
                cite=after["result"]["claims"][0]["citations"][0]
                self.assertEqual(cite["id"],gold.id)
                self.assertEqual(cite["quote"],gold.quote)
                self.assertEqual([len(c) for c in contexts],[5,9])
                self.assertNotIn(gold.id,contexts[0])
                self.assertIn(gold.id,contexts[1])
                self.assertEqual(chat_history(service.db,"lab"),json.loads(json.dumps([before,after])))
                html=_render("lab",[before,after],"token",None,False,9)
                self.assertIn("کیفیت پاسخ تأیید نشده است",html)
                self.assertIn("نمایه آزمایشی بازیابی",html)
            finally:
                service.close()

    def test_invalid_or_nonlocal_profile_rejected(self):
        for limit in (True,0,10,"9"):
            with self.assertRaisesRegex(ValueError,"invalid_local_candidate_limit"):
                local_backend(Budget(2048),"fixture",candidate_limit=limit)
        def external(*_):
            raise AssertionError("not called")
        external.local_candidate_limit=9
        with self.assertRaisesRegex(ValueError,"expanded_candidates_require_local_backend"):
            local_candidate_limit(external)
