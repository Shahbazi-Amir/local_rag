"""Preserve non-retired identity history without restoring inactive contents."""
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
from shutil import copytree
import sqlite3
from tempfile import TemporaryDirectory
from unittest import TestCase

from knowledge_dense import build_dense_index
from knowledge_snapshot import save_dense_snapshot
from knowledge_sparse import build_sparse_index, save_sparse_index
from knowledge_versions import stage_version, move_active, retirement_preview, search_active
from knowledge_restore import export_active, restore_active, identity_head, retirement_head, _identity_digest
from test_factory_table_chat import FixtureEncoder


class RestoreIdentityTests(TestCase):
    def test_history_survives_restore_before_retirement_and_freshness(self):
        with TemporaryDirectory() as work:
            root=Path(work)
            db,store=root/"registry.sqlite3",root/"store"
            review=lambda *_:"disposable fixture only"
            def prepare(tag,name,text,corpus="lab"):
                folder=root/tag
                folder.mkdir()
                p=folder/name
                p.write_text(text,encoding="utf-8")
                index=build_dense_index(FixtureEncoder(),"fixture",corpus,[p])
                d,s=folder/"dense.zip",folder/"sparse.json"
                return d,s,dict(revision="fixture",dense_sha=save_dense_snapshot(index,d),
                                sparse_sha=save_sparse_index(build_sparse_index(index),s)),index.chunks[0].sha256
            def stage(spec,target_db=db,target_store=store):
                d,s,pins,_=spec
                return stage_version(target_db,target_store,d,s,**pins)["id"]
            original=prepare("original","a.txt","بایگانی کبود")
            a=stage(original)
            move_active(db,a,None,review)
            old=root/"old-export"
            old_pin=export_active(db,"lab",old)
            old_identity=identity_head(db,"lab")
            head=retirement_head(db,"lab")
            bridge=prepare("bridge","b.txt","بایگانی کبود")
            stage(bridge)
            revised=prepare("revised","b.txt","بایگانی ویرایش دوم")
            stage(revised)
            clean=prepare("clean","keep.txt","کتابخانه باز")
            clean_id=stage(clean)
            # Other-corpus links must not enter this backup.
            other=prepare("other","foreign.txt","بایگانی کبود","other")
            stage(other)
            latest=identity_head(db,"lab")
            self.assertNotEqual(latest,old_identity)
            self.assertEqual(retirement_head(db,"lab"),head)
            dest=root/"restore"
            def restore(folder,pin,identity):
                return restore_active(folder,pin,dest,review,latest_retirement_sha=head,
                                      latest_identity_sha=identity)
            with self.assertRaisesRegex(ValueError,"identity history does not match trusted"):
                restore(old,old_pin,latest)
            self.assertFalse(dest.exists())
            folder=root/"export"
            pin=export_active(db,"lab",folder)
            manifest=json.loads((folder/"manifest.json").read_bytes())
            self.assertEqual(manifest["schema"],"active-export.v2")
            self.assertEqual(len(manifest["identity_edges"]),4)
            self.assertNotIn("foreign.txt",str(manifest["identity_edges"]))
            with self.assertRaisesRegex(ValueError,"identity history does not match trusted"):
                restore(folder,pin,None)
            # Even a new manifest pin cannot replace the independent identity head.
            tampered=root/"tampered"
            copytree(folder,tampered)
            changed={**manifest,"identity_edges":[e for e in manifest["identity_edges"] if e[0]!="b.txt"]}
            def write(data):
                raw=json.dumps(data,ensure_ascii=False,sort_keys=True).encode()
                (tampered/"manifest.json").write_bytes(raw)
                return sha256(raw).hexdigest()
            with self.assertRaisesRegex(ValueError,"identity history does not match trusted"):
                restore(tampered,write(changed),latest)
            # Structural corruption is rejected even with a matching synthetic head.
            changed={**manifest,"identity_edges":[e for e in manifest["identity_edges"] if e[0]!="a.txt"]}
            with self.assertRaisesRegex(ValueError,"omits active membership"):
                restore(tampered,write(changed),_identity_digest("lab",changed["identity_edges"]))
            self.assertFalse(dest.exists())
            legacy={k:v for k,v in manifest.items() if k!="identity_edges"}
            legacy["schema"]="active-export.v1"
            with self.assertRaisesRegex(ValueError,"unsupported restore schema"):
                restore(tampered,write(legacy),latest)
            restored=restore(folder,pin,latest)
            self.assertEqual(identity_head(restored,"lab"),latest)
            with closing(sqlite3.connect(restored)) as conn:
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM knowledge_versions_v1").fetchone()[0],1)
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM knowledge_identity_edges_v1").fetchone()[0],4)
            self.assertEqual(len(list((dest/"artifacts").glob("*.zip"))),1)
            self.assertEqual(len(list((dest/"artifacts").glob("*.json"))),1)
            self.assertEqual(search_active(restored,"lab","کبود")[0],a)
            # Retire AFTER restore, without reintroducing the inactive aliases.
            self.assertEqual(stage(clean,restored,dest/"artifacts"),clean_id)
            before=retirement_preview(db,clean_id,a)
            after=retirement_preview(restored,clean_id,a)
            for field in ("retired_lineages","retired_hashes"):
                self.assertEqual(before[field],after[field])
            self.assertEqual(after["retired_lineages"],["a.txt","b.txt"])
            self.assertIn(revised[3],after["retired_hashes"])
            move_active(restored,clean_id,a,review,retire_removed_pin=after["sha256"])
            revived=stage(revised,restored,dest/"artifacts")
            with self.assertRaisesRegex(ValueError,"retired source"):
                move_active(restored,revived,clean_id,review)
            self.assertFalse(search_active(restored,"lab","بایگانی")[1])
