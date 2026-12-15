"""Reproduce the terminal-phase / resource-release race on a real conversion."""
from contextlib import contextmanager
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from time import monotonic,sleep
from unittest import TestCase
from factory_jobs import FactoryJobs


class FactoryTerminalTests(TestCase):
    def test_terminal_visible_only_after_work_context_exit(self):
        exiting,release=Event(),Event()
        @contextmanager
        def held():
            yield
            exiting.set()
            if not release.wait(10):
                raise RuntimeError("fixture_timeout")
        with TemporaryDirectory() as work:
            root=Path(work)
            service=FactoryJobs(root/"factory",root/"db.sqlite3",work=held)
            try:
                service.create_corpus("fixture","Fixture")
                first=service.new_upload("fixture")
                raw="جرم نمونه خیالی ۱۲ گرم است.".encode()
                service.upload(first["id"],"first.txt",len(raw),BytesIO(raw))
                second=service.new_upload("fixture")
                service.upload(second["id"],"second.txt",len(raw),BytesIO(raw))
                service.start_conversion(first["id"])
                self.assertTrue(exiting.wait(10),"conversion did not reach resource exit")
                # Before the fix this is already converted while the worker is
                # busy, leading to a reproducible false-ready UI state.
                self.assertEqual(service.get(first["id"])["phase"],"converting")
                with self.assertRaisesRegex(ValueError,"factory_busy"):
                    service.new_upload("fixture")
                with self.assertRaisesRegex(ValueError,"factory_busy"):
                    service.upload(second["id"],"another.txt",len(raw),BytesIO(raw))
                with self.assertRaisesRegex(ValueError,"factory_busy"):
                    service.start_conversion(second["id"])
                release.set()
                deadline=monotonic()+10
                while monotonic()<deadline and service.get(first["id"])["phase"]!="converted":
                    sleep(.005)
                self.assertEqual(service.get(first["id"])["phase"],"converted")
                # No wait/join/retry between observing terminal and next submit.
                service.start_conversion(second["id"])
                service.worker.join(timeout=10)
                self.assertEqual(service.get(second["id"])["phase"],"converted")
                self.assertEqual(len(service.documents()),2)
            finally:
                release.set()
                service.close()

    def test_context_exit_failure_not_reported_as_success(self):
        @contextmanager
        def failed_exit():
            yield
            raise RuntimeError("fixture_exit_failed")
        with TemporaryDirectory() as work:
            root=Path(work)
            service=FactoryJobs(root/"factory",root/"db.sqlite3",work=failed_exit)
            try:
                service.create_corpus("fixture","Fixture")
                job=service.new_upload("fixture")
                raw=b"fixture source"
                service.upload(job["id"],"source.txt",len(raw),BytesIO(raw))
                service.start_conversion(job["id"])
                service.worker.join(timeout=10)
                result=service.get(job["id"])
                self.assertEqual(result["phase"],"failed")
                self.assertEqual(result["error"],"fixture_exit_failed")
                self.assertIsNone(service.current)
            finally:
                service.close()
