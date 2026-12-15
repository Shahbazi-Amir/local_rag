"""Smoke test for an installed source bundle and externally supplied snapshots."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import socket
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from knowledge_registry import list_drafts
from knowledge_versions import move_active, search_active, stage_version
from registry_api import application


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artifacts", type=Path, required=True)
    parser.add_argument("--receipt", type=Path, required=True)
    args = parser.parse_args()
    import numpy as np

    for name, digest in json.loads((ROOT / "SOURCE_SHA256.json").read_bytes()).items():
        if sha256((ROOT / name).read_bytes()).hexdigest() != digest:
            raise ValueError(f"bundle source SHA-256 mismatch: {name}")
    try:
        with socket.socket() as connection:
            connection.connect(("127.0.0.1", 9))
    except PermissionError:
        pass
    except OSError as exc:
        raise RuntimeError("expected OS deny-network profile") from exc
    else:
        raise RuntimeError("network not denied")
    receipt = json.loads(args.receipt.read_bytes())
    pins = dict(revision=receipt["model_revision"], dense_sha=receipt["artifacts"]["dense.zip"],
                sparse_sha=receipt["artifacts"]["sparse.json"])
    with TemporaryDirectory() as work:
        root = Path(work)
        db = root / "registry.sqlite3"
        app = application(db)
        statuses = []
        response = app({"REQUEST_METHOD": "GET", "PATH_INFO": "/api/v1/readiness"},
                       lambda status, _: statuses.append(status))
        assert not json.loads(b"".join(response))["ready"] and statuses == ["503 Service Unavailable"]
        try:
            stage_version(db, root / "store", args.artifacts / "dense.zip",
                          args.artifacts / "sparse.json", **{**pins, "dense_sha": "0" * 64})
        except ValueError:
            assert not db.exists()
        else:
            raise AssertionError("altered pin accepted")
        draft = stage_version(db, root / "store", args.artifacts / "dense.zip",
                              args.artifacts / "sparse.json", **pins)
        assert list_drafts(db) == [draft]
        move_active(db, draft["id"], None, lambda *_: "isolated packaging fixture")
        version, hits = search_active(db, draft["corpus_id"], "کتابخانه")
        assert version == draft["id"] and hits
        response = app({"REQUEST_METHOD": "GET", "PATH_INFO": "/api/v1/readiness"},
                       lambda status, _: statuses.append(status))
        assert json.loads(b"".join(response))["ready"] and statuses[-1] == "200 OK"
        print(json.dumps({"exit": 0, "numpy": np.__version__, "python": sys.version.split()[0],
                          "venv": sys.prefix != sys.base_prefix, "network_denied": True,
                          "ready_without_active": False, "ready_with_fixture_active": True, "artifact_tamper_rejected": True,
                          "draft_members": draft["members"], "install_profile": "snapshot-core"},
                         indent=2))


if __name__ == "__main__":
    main()
