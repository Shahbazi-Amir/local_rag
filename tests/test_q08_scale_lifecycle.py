"""200 distinct authored TXT fixtures, NOT full articles or scientific evaluation."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from time import perf_counter
import json
import numpy as np
from knowledge_dense import build_dense_index
from knowledge_snapshot import save_dense_snapshot
from knowledge_sparse import build_sparse_index, save_sparse_index
from knowledge_versions import stage_version, move_active, active_dense_index, search_active
from knowledge_restore import export_active, restore_active, retirement_head, identity_head
from generation import Claim, GenerationResult
from knowledge_chat import chat_turn, chat_history

class Encoder:
    def __init__(self):
        self.rows=0
    def encode(self,texts,**kwargs):
        self.rows+=len(texts)
        return np.ones((len(texts),384),dtype=np.float32)


class ScaleLifecycleTests(TestCase):
    def test_100_plus_100_to_100_retirement_and_restore(self):
        with TemporaryDirectory() as work:
            root=Path(work)
            db=root/"registry.sqlite3"
            corpus="scale-fixture"
            groups={}
            for g in ("a","b"):
                group=[]
                for n in range(100):
                    name=f"marker{g}{n:03d}"
                    p=root/(name+".txt")
                    p.write_text(name+" متن مصنوعی برای آزمون عضویت",encoding="utf-8")
                    group.append(p)
                groups[g]=group
            model=Encoder()
            stages=[]
            review=lambda *_:"synthetic lifecycle fixture only"
            def stage(tag,files,previous=None):
                start=perf_counter()
                before=model.rows
                ix=build_dense_index(model,"scale-fixture-v1",corpus,files,previous)
                dense=root/(tag+".zip")
                sparse=root/(tag+".json")
                d=stage_version(db,root/"store",dense,sparse,revision=ix.model_revision,
                    dense_sha=save_dense_snapshot(ix,dense),sparse_sha=save_sparse_index(build_sparse_index(ix),sparse))
                self.assertEqual(len({c.source for c in ix.chunks}),len(files))
                stages.append({"tag":tag,"documents":len(files),"chunks":len(ix.chunks),
                               "new_inputs":model.rows-before,"seconds":perf_counter()-start})
                return d["id"],ix
            def answer(_q,hits,_v):
                c=hits[0][0]
                return GenerationResult("local","fixture","answered",(Claim(c.quote,(c,)),),"extractive")
            a,ia=stage("A",groups["a"])
            move_active(db,a,None,review)
            chat_turn(db,corpus,"markera000",answer)
            self.assertEqual(len(chat_history(db,corpus)),1)
            ab,iab=stage("AB",groups["a"]+groups["b"],ia)
            self.assertEqual(active_dense_index(db,corpus).manifest,ia.manifest)
            def rejected(*_):
                raise ValueError("fixture gate denied")
            with self.assertRaisesRegex(ValueError,"fixture gate denied"):
                move_active(db,ab,a,rejected)
            self.assertEqual(active_dense_index(db,corpus).manifest,ia.manifest)
            move_active(db,ab,a,review)
            self.assertEqual(len(active_dense_index(db,corpus).chunks),200)
            move_active(db,a,ab,review,rollback=True)
            move_active(db,ab,a,review)
            stale=root/"stale"
            oldpin=export_active(db,corpus,stale)
            b,ib=stage("B",groups["b"],iab)
            self.assertEqual(stages[1]["new_inputs"],100)
            self.assertEqual(stages[2]["new_inputs"],0)
            move_active(db,b,ab,review,retire_source_hashes=[c.sha256 for c in ia.chunks])
            self.assertFalse(chat_history(db,corpus))
            self.assertEqual({c.source for c in active_dense_index(db,corpus).chunks},{p.name for p in groups["b"]})
            for n in (0,49,99):
                self.assertFalse(search_active(db,corpus,f"markera{n:03d}")[1])
                self.assertEqual(search_active(db,corpus,f"markerb{n:03d}")[1][0][0].source,f"markerb{n:03d}.txt")
            with self.assertRaisesRegex(ValueError,"retired source"):
                move_active(db,ab,b,review,rollback=True)
            pins=dict(latest_retirement_sha=retirement_head(db,corpus),latest_identity_sha=identity_head(db,corpus))
            with self.assertRaisesRegex(ValueError,"trusted current state"):
                restore_active(stale,oldpin,root/"bad",review,**pins)
            self.assertFalse((root/"bad").exists())
            fresh=root/"fresh"
            export=root/"export"
            pin=export_active(db,corpus,export)
            restored=restore_active(export,pin,fresh,review,**pins)
            self.assertEqual(active_dense_index(restored,corpus).manifest,ib.manifest)
            self.assertFalse(search_active(restored,corpus,"markera000")[1])
            self.assertEqual(search_active(restored,corpus,"markerb099")[1][0][0].source,"markerb099.txt")
            print("Q08_SYNTHETIC_LIFECYCLE "+json.dumps({"stages":stages,"fixture_only":True,
                "gate_reject":True,"rollback_before_retirement":True,"retired_rollback_reject":True,
                "stale_restore_reject":True,"active_restore":True,"active_history_hidden":True,
                "actual_models":False,"full_articles":False}),flush=True)
