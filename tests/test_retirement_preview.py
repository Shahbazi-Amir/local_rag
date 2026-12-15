"""Pinned retirement plans against a real disposable registry, no actual models."""
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
import sqlite3

from factory_jobs import FactoryJobs
from factory_q03_cloud import upload, activate, wait
from test_factory_table_chat import FixtureEncoder
from knowledge_versions import move_active, retirement_preview, search_active, active_versions
from knowledge_restore import export_active, restore_active, retirement_head, identity_head


class RetirementPreviewTests(TestCase):
    def test_preview_binding_transaction_and_restore(self):
        with TemporaryDirectory() as work:
            root=Path(work)
            service=FactoryJobs(root/"factory", root/"db.sqlite3",
                                e5=root/"fixture",loader=FixtureEncoder)
            try:
                service.create_corpus("lab","fixture")
                docs=upload(service,"lab",{"old.txt":"بایگانی کبود بسته شد.",
                                           "keep.txt":"کتابخانه باز است."})
                a,_,_=activate(service,"lab",docs,None)
                rev=upload(service,"lab",{"old.txt":"بایگانی کبود ویرایش دوم."})
                b,_,_=activate(service,"lab",{**docs,**rev},a)
                # Same declared lineage in new version, so replacement alone
                # is not a permanent retirement.
                with self.assertRaisesRegex(ValueError,"no removed source lineage"):
                    retirement_preview(service.db,a,b)
                c=wait(service,service.build("lab","remove",[rev["old.txt"]],b),"staged")["draft"]["id"]
                old_export=root/"old-export"
                old_pin=export_active(service.db,"lab",old_export)
                plan=retirement_preview(service.db,c,b)
                self.assertEqual(len(plan["removed"]),1)
                self.assertEqual(plan["removed"][0][0],"old.txt")
                self.assertEqual(len(plan["retired_hashes"]),2)
                review=lambda *_:"fixture only"
                move_active(service.db,a,b,review,rollback=True)
                move_active(service.db,b,a,review,rollback=True)
                with self.assertRaisesRegex(ValueError,"stale retirement preview"):
                    move_active(service.db,c,b,review,retire_removed_pin=plan["sha256"])
                plan=retirement_preview(service.db,c,b)
                with closing(sqlite3.connect(service.db)) as db,db:
                    db.execute("""CREATE TRIGGER fail_event BEFORE INSERT ON knowledge_events_v1
                                  BEGIN SELECT RAISE(ABORT,'fixture interruption'); END""")
                head=retirement_head(service.db,"lab")
                with self.assertRaises(sqlite3.IntegrityError):
                    move_active(service.db,c,b,review,retire_removed_pin=plan["sha256"])
                self.assertEqual(active_versions(service.db)[0]["active_id"],b)
                self.assertEqual(retirement_head(service.db,"lab"),head)
                with closing(sqlite3.connect(service.db)) as db,db:
                    db.execute("DROP TRIGGER fail_event")
                move_active(service.db,c,b,review,retire_removed_pin=plan["sha256"])
                self.assertFalse(search_active(service.db,"lab","کبود")[1])
                for old in (a,b):
                    with self.assertRaisesRegex(ValueError,"retired source"):
                        move_active(service.db,old,c,review,rollback=True)
                latest=retirement_head(service.db,"lab")
                with self.assertRaisesRegex(ValueError,"trusted current state"):
                    restore_active(old_export,old_pin,root/"stale",review,latest_retirement_sha=latest, latest_identity_sha=identity_head(service.db,"lab"))
                self.assertFalse((root/"stale").exists())
                export=root/"new-export"
                pin=export_active(service.db,"lab",export)
                restored=restore_active(export,pin,root/"restored",review,latest_retirement_sha=latest, latest_identity_sha=identity_head(service.db,"lab"))
                self.assertEqual(search_active(restored,"lab","کتابخانه")[0],c)
                self.assertFalse(search_active(restored,"lab","کبود")[1])
                self.assertEqual(retirement_head(restored,"lab"),latest)
            finally:
                service.close()
