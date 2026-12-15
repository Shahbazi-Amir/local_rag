"""Stage pinned data and exercise the WSGI contract without external network."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from wsgiref.util import setup_testing_defaults

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from knowledge_registry import stage_draft
from registry_api import application


def main():
    checkpoint = json.loads((ROOT / "docs/reports/execution/2026-12-14_015_R1_INDEX_RESUME.json").read_bytes())
    path = ROOT / checkpoint["artifact_directory"]
    pins = dict(revision=checkpoint["model_revision"], dense_sha=checkpoint["artifacts"]["dense.zip"],
                sparse_sha=checkpoint["artifacts"]["sparse.json"])
    with TemporaryDirectory() as work:
        db = Path(work) / "registry.sqlite3"
        app = application(db)

        def request(route, method="GET"):
            env, statuses = {}, []
            setup_testing_defaults(env)
            env.update(PATH_INFO=route, REQUEST_METHOD=method)
            data = b"".join(app(env, lambda status, headers: statuses.append(status)))
            return statuses[0], data.decode()

        unavailable, _ = request("/api/v1/drafts")
        assert unavailable.startswith("503") and not db.exists()
        try:
            stage_draft(db, path / "dense.zip", path / "sparse.json",
                        **{**pins, "sparse_sha": "0" * 64})
        except ValueError:
            assert not db.exists()
        else:
            raise AssertionError("unverified artifact staged")
        staged = stage_draft(db, path / "dense.zip", path / "sparse.json", **pins)
        assert stage_draft(db, path / "dense.zip", path / "sparse.json", **pins) == staged
        ok, body = request("/api/v1/drafts")
        assert ok.startswith("200") and json.loads(body)["drafts"] == [staged]
        _, html = request("/")
        assert 'dir="rtl"' in html and "پیش‌نویس" in html
        blocked, _ = request("/api/v1/drafts", "POST")
        missing, _ = request("/api/v1/unknown")
        assert blocked.startswith("405") and missing.startswith("404")
        print(json.dumps({"exit": 0, "draft": staged, "api_status": [ok, blocked, missing, unavailable],
                          "idempotent": True, "tampered_pin_rejected": True, "rtl_preview": True},
                         ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
