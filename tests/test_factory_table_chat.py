"""Legacy migration and actual DB/history with model-free encoder and selector."""
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import numpy as np

class FixtureEncoder:
    max_seq_length = 512
    def tokenizer(self, text, **kwargs):
        return {'input_ids': list(range(len(text.split()) + 2))}
    def encode(self, inputs, **kwargs):
        v = np.zeros((len(inputs),384),dtype=np.float32)
        v[:,0] = 1
        return v

from factory_q03_cloud import upload, wait, activate
from factory_jobs import FactoryJobs, write_json
from generation import Claim, GenerationError, GenerationResult
from knowledge_chat import chat_turn, chat_history, local_backend
from knowledge_dense import build_prepared_index
from knowledge_sparse import build_sparse_index, save_sparse_index
from knowledge_snapshot import save_dense_snapshot
from knowledge_versions import active_dense_index, active_versions, stage_version, move_active
from knowledge import normalize_persian
from table_context import HEADER, ROW, LEGACY, role
from test_table_context import Budget

# Force a long CSV to produce the real individual-row snapshot.
TABLE = "شناسه,مقدار\n" + "".join(f"نمونه یکتا {i}, {i+1000}\n" for i in range(1,110))


class TableChatIntegration(TestCase):
    def test_explicit_migration_and_linked_citations(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            model = FixtureEncoder()
            service = FactoryJobs(root/"factory", root/"db.sqlite3",
                                  e5=root/"fixture", loader=lambda:model)
            try:
                service.create_corpus("lab","fixture")
                docs = upload(service,"lab",{"table.csv":TABLE})
                current, staged, _ = activate(service,"lab",docs,None)
                dense = active_dense_index(service.db,"lab")
                header, = (c for c in dense.chunks if role(c)==HEADER)
                rows = sorted((c for c in dense.chunks if role(c)==ROW),key=lambda c:c.start)
                self.assertEqual(len(rows),109)
                # Reconstruct a prior group snapshot with exact original slices.
                # This is fixture migration, not modifying any existing workspace.
                from factory_validation import table_passage_spans
                from hashlib import sha256
                text = "".join(c.quote for c in [header,*rows])
                spans = table_passage_spans(model,text)
                self.assertGreater(len(spans),1)
                old = [replace(header,id=sha256(f"legacy:{lo}:{hi}".encode()).hexdigest(),
                               quote=text[lo:hi],start=header.start+lo,end=header.start+hi,
                               part=header.part[:-len(HEADER)]+LEGACY) for lo,hi in spans]
                index = build_prepared_index(model,"fixture","lab",
                    [(c,replace(c,quote=normalize_persian(c.quote,"persian.v2").text)) for c in old],
                    schema="part-membership.v1",normalization="persian.v2")
                d,s=root/"old.zip",root/"old.json"
                legacy=stage_version(service.db,service.root/"artifacts",d,s,revision="fixture",
                     dense_sha=save_dense_snapshot(index,d),sparse_sha=save_sparse_index(build_sparse_index(index),s))
                membership = staged["membership"]
                write_json(service.root/"memberships"/f'{legacy["id"]}.json',membership)
                move_active(service.db,legacy["id"],current,lambda *_:"fixture legacy snapshot")
                q="مقدار نمونه یکتا 108 چیست؟"
                # Bind the selector inside the patch; adapt_pilot captures it.
                with patch("local_rag.select_evidence",side_effect=AssertionError("legacy must abstain")):
                    generate=local_backend(Budget(2048),"fixture-selector")
                    before=chat_turn(service.db,"lab",q,generate)
                self.assertEqual(before["result"]["status"],"no_evidence")
                job=service.build("lab","replace",list(docs.values()),legacy["id"])
                new=wait(service,job,"staged")["draft"]["id"]
                self.assertEqual(active_versions(service.db)[0]["active_id"],legacy["id"])
                service.activation_guard(new,legacy["id"],False)
                move_active(service.db,new,legacy["id"],lambda *_:"fixture migration")
                gold,=(c for c in active_dense_index(service.db,"lab").chunks if role(c)==ROW and "1108" in c.quote)
                self.assertNotEqual(new,legacy["id"])
                def select(_llm,_q,candidates):
                    return str(next(i for i,(c,_) in enumerate(candidates,1) if c.id==gold.id))
                with patch("local_rag.select_evidence",side_effect=select):
                    generate=local_backend(Budget(2048),"fixture-selector")
                    after=chat_turn(service.db,"lab",q,generate)
                claims=after["result"]["claims"]
                self.assertEqual(len(claims),1)
                self.assertEqual(claims[0]["text"],gold.quote)
                self.assertEqual([c["id"] for c in claims[0]["citations"]],[gold.id,header.id])
                for selected in (gold,header):
                    detail=service.witness_detail("lab",new,selected.id)
                    self.assertEqual(detail["quote"],selected.quote)
                    self.assertEqual(detail["before"]+detail["quote"]+detail["after"],text)
                    self.assertEqual(detail["part"],selected.part)
                with self.assertRaises(LookupError):
                    service.witness_detail("lab",legacy["id"],gold.id)
                with self.assertRaises(LookupError):
                    service.witness_detail("lab",new,"f"*64)
                self.assertEqual(len(chat_history(service.db,"lab")),1)
                self.assertEqual(chat_history(service.db,"lab")[0]["version_id"],new)
                with self.assertRaisesRegex(ValueError,"empty_or_unchanged_membership"):
                    service.build("lab","replace",list(docs.values()),new)
                # A forged locator with a valid ID must never reach history.
                def forged(question,hits,version):
                    c=hits[0][0]
                    return GenerationResult("fixture","bad","answered",
                        (Claim(c.quote,(replace(c,start=c.start+1),)),),"extractive")
                with self.assertRaisesRegex(GenerationError,"citation differs"):
                    chat_turn(service.db,"lab",q,forged)
                self.assertEqual(len(chat_history(service.db,"lab")),1)
            finally:
                service.close()
