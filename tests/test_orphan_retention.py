"""Real disposable Factory artifacts, explicit audit, stale plan and CLI."""
from contextlib import closing
from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import time_ns
from unittest import TestCase
from unittest.mock import patch

from factory_jobs import FactoryJobs
from factory_q03_cloud import upload, activate, wait
from test_factory_table_chat import FixtureEncoder
from knowledge_versions import (orphan_retention_preview, apply_orphan_retention,
    purge_unreferenced_artifacts, search_active, move_active, active_versions)
from knowledge_restore import identity_head, retirement_head
from owner_pilot import own_workspace


class OrphanRetentionTests(TestCase):
    def test_pinned_orphan_plan_and_cli(self):
        with TemporaryDirectory() as work:
            root=Path(work)
            (root/"factory-pilot.json").write_text('{"schema":"local-rag-factory-pilot.v1"}')
            service=FactoryJobs(root/"factory",root/"registry.sqlite3",
                                e5=root/"fixture",loader=FixtureEncoder)
            db=service.db
            store=service.root/"artifacts"
            try:
                service.create_corpus("lab","fixture")
                docs=upload(service,"lab",{"a.txt":"بایگانی کبود"})
                a,_,_=activate(service,"lab",docs,None)
                rev=upload(service,"lab",{"a.txt":"کتابخانه باز"})
                b,_,_=activate(service,"lab",rev,a)
                add=upload(service,"lab",{"c.txt":"موزه باز"})
                c=wait(service,service.build("lab","replace",[add["c.txt"]],b),"staged")["draft"]["id"]
                with closing(sqlite3.connect(db)) as conn:
                    refs={Path(p) for row in conn.execute("SELECT dense,sparse FROM knowledge_versions_v1") for p in row}
                self.assertGreaterEqual(len(refs),3)
            finally:
                service.close()
            identity,retirement=identity_head(db,"lab"),retirement_head(db,"lab")
            def orphan(data):
                p=store/(sha256(data).hexdigest()+".json")
                p.write_bytes(data)
                return p
            x,y=orphan(b"disposable one"),orphan(b"disposable two")
            linked=orphan(b"hard linked")
            os.link(linked,root/"external-copy")
            symlink=store/("0"*64+".zip")
            symlink.symlink_to(next(iter(refs)))
            unrelated=store/"notes.txt"
            unrelated.write_text("unchanged")
            cutoff=time_ns()
            recent=orphan(b"new orphan")
            os.utime(recent,ns=(cutoff+1000000,cutoff+1000000))
            plan=orphan_retention_preview(db,store,older_than_ns=cutoff)
            self.assertEqual({e["name"] for e in plan["entries"]},{x.name,y.name})
            self.assertEqual(plan["total_bytes"],x.stat().st_size+y.stat().st_size)
            self.assertTrue(x.exists() and y.exists())
            self.assertEqual(set(purge_unreferenced_artifacts(db,store,[x.name,y.name,linked.name,*[p.name for p in refs]],older_than_ns=cutoff)),
                             {x.name,y.name})
            with self.assertRaisesRegex(ValueError,"stale orphan retention"):
                apply_orphan_retention(db,store,older_than_ns=cutoff,preview_sha="0"*64)
            # Replace an orphan with identical bytes; inode/ctime pin must change.
            old=x.read_bytes()
            x.unlink()
            x.write_bytes(old)
            os.utime(x,ns=(cutoff-1000000,cutoff-1000000))
            with self.assertRaisesRegex(ValueError,"stale orphan retention"):
                apply_orphan_retention(db,store,older_than_ns=cutoff,preview_sha=plan["sha256"])
            self.assertTrue(x.exists() and y.exists())
            # Corrupt another eligible orphan: audit fails before deleting any file.
            broken=store/("1"*64+".json")
            broken.write_bytes(b"bad")
            os.utime(broken,ns=(cutoff-1000000,cutoff-1000000))
            with self.assertRaisesRegex(ValueError,"does not match its pin"):
                orphan_retention_preview(db,store,older_than_ns=cutoff)
            self.assertTrue(x.exists() and y.exists())
            broken.unlink()
            command=[sys.executable,"-B",str(Path(__file__).resolve().parents[1]/"owner_pilot.py"),
                     "audit-orphans","--workspace",str(root),"--older-than-ns",str(cutoff)]
            with own_workspace(root):
                result=subprocess.run(command,capture_output=True,timeout=15)
                self.assertNotEqual(result.returncode,0)
                self.assertIn(b"already in use",result.stderr)
            audit=json.loads(subprocess.check_output(command,timeout=15))
            self.assertFalse(audit["applied"])
            self.assertTrue(x.exists() and y.exists())
            applied=json.loads(subprocess.check_output(command+["--apply-preview",audit["sha256"]],timeout=15))
            self.assertTrue(applied["applied"])
            self.assertEqual(applied["sha256"],audit["sha256"])
            self.assertFalse(x.exists() or y.exists())
            self.assertTrue(all(p.is_file() for p in refs))
            self.assertTrue(linked.exists() and recent.exists() and symlink.is_symlink() and unrelated.exists())
            self.assertEqual((identity_head(db,"lab"),retirement_head(db,"lab")),(identity,retirement))
            self.assertEqual(search_active(db,"lab","کتابخانه")[0],b)
            move_active(db,a,b,lambda *_:"fixture",rollback=True)
            self.assertTrue(search_active(db,"lab","کبود")[1])
            move_active(db,c,a,lambda *_:"fixture")
            self.assertTrue(search_active(db,"lab","موزه")[1])
            with self.assertRaisesRegex(ValueError,"different registry"):
                orphan_retention_preview(root/"other.sqlite3",store,older_than_ns=cutoff)
