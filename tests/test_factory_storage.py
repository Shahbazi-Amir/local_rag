"""Logical quota admission, explicit expansion, read-only recovery, disk reserve."""
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch
from factory_jobs import FactoryJobs
from factory_storage import MIB,PRIVATE_LIMIT,DISK_RESERVE,quota_bytes,logical_usage


class StorageTests(TestCase):
    def test_explicit_quota_reopen_and_low_disk(self):
        with TemporaryDirectory() as temp:
            root=Path(temp)
            db=root/"registry.sqlite3"
            private=root/"factory"
            service=FactoryJobs(private,db)
            try:
                service.create_corpus("lab","Lab")
                job=service.new_upload("lab")
                pad=private/"existing-retained.bin"
                with pad.open("wb") as stream:
                    stream.truncate(PRIVATE_LIMIT+MIB)
                before=service.get(job["id"])
                with self.assertRaisesRegex(ValueError,"private_quota"):
                    service.upload(job["id"],"sample.txt",4,BytesIO(b"data"))
                self.assertEqual(service.get(job["id"]),before)
                self.assertEqual(pad.stat().st_size,PRIVATE_LIMIT+MIB)
                self.assertTrue(service.storage_status()["over_quota"])
            finally:
                service.close()
            service=FactoryJobs(private,db,private_limit=quota_bytes(512))
            try:
                self.assertEqual(service.storage_status()["limit_bytes"],512*MIB)
                got=service.upload(job["id"],"sample.txt",4,BytesIO(b"data"))
                self.assertEqual(got["bytes"],4)
                service.start_conversion(job["id"])
                service.worker.join(timeout=60)
                state=service.get(job["id"])
                self.assertEqual(state["phase"],"converted",state)
                ident,=state["documents"]
                doc,side,md=service.get_document(ident)
                before=md.read_bytes()
                with patch("factory_storage.disk_usage",return_value=SimpleNamespace(free=DISK_RESERVE-1)):
                    self.assertTrue(service.storage_status()["disk_low"])
                    with self.assertRaisesRegex(ValueError,"private_disk_headroom"):
                        service.review(ident,0,edited="changed",reviewer="fixture",note="fixture")
                    with self.assertRaisesRegex(ValueError,"private_disk_headroom"):
                        service.new_upload("lab")
                    with self.assertRaisesRegex(ValueError,"private_disk_headroom"):
                        service.bundle(job["id"],BytesIO())
                self.assertEqual(service.get_document(ident)[2].read_bytes(),before)
                self.assertEqual(service.get_document(ident)[0]["revision"],0)
                self.assertFalse((md.parent/"1.md").exists())
                self.assertEqual(pad.stat().st_size,PRIVATE_LIMIT+MIB)
                service.review(ident,0,edited="changed",reviewer="fixture",note="fixture")
                self.assertEqual(service.get_document(ident)[0]["revision"],1)
                self.assertEqual(md.read_bytes(),before)
            finally:
                service.close()

    def test_registry_accounting_and_invalid_bounds(self):
        with TemporaryDirectory() as temp:
            root=Path(temp)
            private=root/"factory"
            private.mkdir()
            (private/"original").write_bytes(b"abc")
            db=root/"registry.sqlite3"
            db.write_bytes(b"1234")
            (root/"registry.sqlite3-wal").write_bytes(b"56")
            self.assertEqual(logical_usage(private,db),9)
            for value in (255,4097,True,512.5,"512"):
                with self.assertRaisesRegex(ValueError,"invalid_private_quota"):
                    quota_bytes(value)
            (private/"link").symlink_to(db)
            with self.assertRaisesRegex(ValueError,"invalid_private_storage_entry"):
                logical_usage(private,db)
