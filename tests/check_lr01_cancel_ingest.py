"""Cancel a running batch without publishing and retry it from the checkpoint."""
from base64 import b64encode
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from threading import Event
from time import monotonic, sleep

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ingest_jobs import IngestJobs
from knowledge_registry import list_drafts


def main():
    import numpy as np
    started, allow = Event(), Event()

    class Encoder:
        calls = 0

        def encode(self, texts, **kwargs):
            self.calls += 1
            started.set()
            assert allow.wait(5)
            return np.ones((len(texts), 384), dtype=np.float32)

    with TemporaryDirectory() as work:
        root = Path(work)
        model = Encoder()
        jobs = IngestJobs(root / "registry.sqlite3", root / "runtime", model, "contract")
        files = [{"name": "library.txt", "base64": b64encode("کتابخانه باز است".encode()).decode()}]
        identifier = jobs.start("cancel-dev", files)
        assert started.wait(5)
        jobs.cancel(identifier)
        assert jobs.start("cancel-dev", files) == identifier
        allow.set()

        def wait_for(phase):
            deadline = monotonic() + 5
            while monotonic() < deadline:
                if jobs.get(identifier)["phase"] == phase:
                    return
                sleep(0.01)
            raise AssertionError(jobs.get(identifier))

        wait_for("cancelled")
        try:
            assert not list_drafts(root / "registry.sqlite3")
        except Exception as exc:
            import sqlite3
            if not isinstance(exc, sqlite3.OperationalError) or "no such table" not in str(exc):
                raise
        assert jobs.start("cancel-dev", files) == identifier
        wait_for("staged")
        assert model.calls == 1
        assert len(list_drafts(root / "registry.sqlite3")) == 1
        print(json.dumps({"exit": 0, "cancelled_while_indexing": True,
                          "no_draft_after_cancel": True, "retry_same_id": True,
                          "encoder_calls_total": model.calls, "fixture_encoder": True}, indent=2))


if __name__ == "__main__":
    main()
