"""Transitive alias retirement, conflict preview, and concurrent activation."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from threading import Barrier
from unittest import TestCase

from knowledge_dense import build_dense_index
from knowledge_snapshot import save_dense_snapshot
from knowledge_sparse import build_sparse_index, save_sparse_index
from knowledge_versions import stage_version, move_active, retirement_preview, search_active, active_versions
from knowledge_restore import export_active, restore_active, retirement_head, identity_head
from test_factory_table_chat import FixtureEncoder


class RetirementAliasesTests(TestCase):
    def test_transitive_known_aliases_preview_and_restore(self):
        with TemporaryDirectory() as work:
            root=Path(work)
            db,store=root/"registry.sqlite3",root/"store"
            review=lambda *_:"disposable fixture only"
            def prepare(tag,name,text,corpus="lab",lineage=None):
                folder=root/tag
                folder.mkdir()
                path=folder/name
                path.write_text(text,encoding="utf-8")
                index=build_dense_index(FixtureEncoder(),"fixture",corpus,[path])
                d,s=folder/"dense.zip",folder/"sparse.json"
                pins=dict(revision="fixture",dense_sha=save_dense_snapshot(index,d),
                          sparse_sha=save_sparse_index(build_sparse_index(index),s),
                          source_lineage={name:lineage or name})
                return d,s,pins,index.chunks[0].sha256
            def stage(spec,target_db=db,target_store=store):
                d,s,pins,_=spec
                return stage_version(target_db,target_store,d,s,**pins)["id"]
            original=prepare("original","a.txt","بایگانی کبود")
            a=stage(original)
            move_active(db,a,None,review)
            # Same bytes under B, B revised, same revised bytes under C,
            # and C revised. No heuristic matching: exact recorded edges only.
            bridge_b=prepare("bridge_b","b.txt","بایگانی کبود")
            stage(bridge_b)
            revised_b=prepare("revised_b","b.txt","بایگانی ویرایش دوم")
            b=stage(revised_b)
            bridge_c=prepare("bridge_c","c.txt","بایگانی ویرایش دوم")
            stage(bridge_c)
            revised_c=prepare("revised_c","c.txt","بایگانی ویرایش سوم")
            c=stage(revised_c)
            clean=stage(prepare("clean","keep.txt","کتابخانه باز است"))
            other=stage(prepare("other","a.txt","بایگانی کبود",corpus="other"))
            move_active(db,other,None,review)
            for alias in (b,c):
                with self.assertRaisesRegex(ValueError,"conflicts with retained source"):
                    retirement_preview(db,alias,a)
            plan=retirement_preview(db,clean,a)
            self.assertEqual(plan["retired_lineages"],["a.txt","b.txt","c.txt"])
            self.assertEqual(set(plan["retired_hashes"]),{original[3],revised_b[3],revised_c[3]})
            # A staged historical alias changes the pin without moving active.
            bridge_d=prepare("bridge_d","d.txt","بایگانی ویرایش سوم")
            stage(bridge_d)
            with self.assertRaisesRegex(ValueError,"stale retirement preview"):
                move_active(db,clean,a,review,retire_removed_pin=plan["sha256"])
            plan=retirement_preview(db,clean,a)
            self.assertIn("d.txt",plan["retired_lineages"])
            move_active(db,clean,a,review,retire_removed_pin=plan["sha256"])
            for alias in (a,b,c):
                with self.assertRaisesRegex(ValueError,"retired source"):
                    move_active(db,alias,clean,review)
            self.assertFalse(search_active(db,"lab","بایگانی")[1])
            self.assertTrue(search_active(db,"other","بایگانی")[1])
            self.assertEqual(search_active(db,"other","بایگانی")[0],other)
            # Both directions of a novel bridge are denied at stage.
            new_alias=prepare("new_alias","new.txt","بایگانی کبود")
            new_revision=prepare("new_revision","d.txt","محتوای تغییر یافته")
            for spec in (new_alias,new_revision):
                with self.assertRaisesRegex(ValueError,"retired source alias"):
                    stage(spec)
            # Active-only backup preserves all closed keys/hashes.
            folder=root/"export"
            pin=export_active(db,"lab",folder)
            head=retirement_head(db,"lab")
            dest=root/"restore"
            restored=restore_active(folder,pin,dest,review,latest_retirement_sha=head, latest_identity_sha=identity_head(db,"lab"))
            self.assertEqual(retirement_head(restored,"lab"),head)
            for spec in (new_alias,new_revision):
                with self.assertRaisesRegex(ValueError,"retired source alias"):
                    stage(spec,restored,dest/"artifacts")
            old=stage(revised_c,restored,dest/"artifacts")
            with self.assertRaisesRegex(ValueError,"retired source"):
                move_active(restored,old,clean,review)

    def test_competing_retirement_confirms_and_stale_chat(self):
        from knowledge_chat import chat_turn, chat_history
        from generation import GenerationResult
        with TemporaryDirectory() as work:
            root=Path(work)
            db=root/"registry.sqlite3"
            def stage(tag,text):
                txt,d,s=(root/f"{tag}.{suffix}" for suffix in ("txt","zip","json"))
                txt.write_text(text,encoding="utf-8")
                index=build_dense_index(FixtureEncoder(),"fixture","lab",[txt])
                return stage_version(db,root/"store",d,s,revision="fixture",
                     dense_sha=save_dense_snapshot(index,d),
                     sparse_sha=save_sparse_index(build_sparse_index(index),s))["id"]
            a,b,c=stage("a","بایگانی کبود"),stage("b","کتابخانه باز"),stage("c","موزه باز")
            review=lambda *_:"disposable fixture"
            move_active(db,a,None,review)
            plans={v:retirement_preview(db,v,a) for v in (b,c)}
            ready=Barrier(2)
            def compete(v):
                ready.wait(timeout=5)
                try:
                    move_active(db,v,a,review,retire_removed_pin=plans[v]["sha256"])
                    return "confirmed"
                except ValueError as exc:
                    self.assertIn("active version conflict",str(exc))
                    return "conflict"
            with ThreadPoolExecutor(2) as pool:
                self.assertEqual(sorted(pool.map(compete,(b,c))),["confirmed","conflict"])
            winner=active_versions(db)[0]["active_id"]
            loser=c if winner==b else b
            self.assertFalse(search_active(db,"lab","بایگانی")[1])
            with closing(sqlite3.connect(db)) as conn:
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM knowledge_events_v1").fetchone()[0],2)
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM knowledge_retired_lineage_v1").fetchone()[0],1)
            def interrupted(_question,_hits,_version):
                move_active(db,loser,winner,review)
                move_active(db,winner,loser,review,rollback=True)
                return GenerationResult("fixture","fixture","no_evidence",(),"extractive")
            with self.assertRaisesRegex(ValueError,"changed during generation"):
                chat_turn(db,"lab","باز",interrupted)
            self.assertEqual(chat_history(db,"lab"),[])
