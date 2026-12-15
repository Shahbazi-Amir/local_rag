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

from arvan_chat import load_arvan_chat
from generation import GenerationError
from knowledge_registry import list_drafts
from knowledge_versions import move_active, search_active, stage_version
from registry_api import application


def verify_sources():
    for name, digest in json.loads((ROOT / "SOURCE_SHA256.json").read_bytes()).items():
        if sha256((ROOT / name).read_bytes()).hexdigest() != digest:
            raise ValueError(f"bundle source SHA-256 mismatch: {name}")


def require_network_denied():
    try:
        with socket.socket() as connection:
            connection.connect(("127.0.0.1", 9))
    except PermissionError:
        pass
    except OSError as exc:
        raise RuntimeError("expected OS deny-network profile") from exc
    else:
        raise RuntimeError("network not denied")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artifacts", type=Path, required=True)
    parser.add_argument("--receipt", type=Path, required=True)
    parser.add_argument("--arvan-policy", type=Path)
    parser.add_argument("--arvan-policy-sha")
    parser.add_argument("--arvan-ledger", type=Path)
    args = parser.parse_args()
    if args.arvan_policy and not (args.arvan_policy_sha and args.arvan_ledger):
        parser.error("a policy requires a pinned SHA and existing ledger")
    import numpy as np

    verify_sources()
    require_network_denied()
    generate = (load_arvan_chat(args.arvan_policy, args.arvan_policy_sha, ledger=args.arvan_ledger)
                if args.arvan_policy else None)
    receipt = json.loads(args.receipt.read_bytes())
    pins = dict(revision=receipt["model_revision"], dense_sha=receipt["artifacts"]["dense.zip"],
                sparse_sha=receipt["artifacts"]["sparse.json"])
    with TemporaryDirectory() as work:
        root = Path(work)
        db = root / "registry.sqlite3"
        app = application(db, generate)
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
        readiness = json.loads(b"".join(response))
        assert readiness["ready"] and statuses[-1] == "200 OK"
        if generate:
            assert readiness["generation_profile"] == "arvan-gemini"
            assert generate.ledger == args.arvan_ledger.resolve()
            try:
                generate("پرسش آزمایشی", hits, "unapproved-smoke-id")
            except GenerationError as exc:
                assert "not approved" in str(exc)
            else:
                raise AssertionError("unapproved snapshot accepted")
        print(json.dumps({"exit": 0, "numpy": np.__version__, "python": sys.version.split()[0],
                          "venv": sys.prefix != sys.base_prefix, "network_denied": True,
                          "ready_without_active": False, "ready_with_fixture_active": True, "artifact_tamper_rejected": True,
                          "draft_members": draft["members"], "install_profile": "snapshot-core",
                          "generation_profile": readiness["generation_profile"],
                          "arvan_policy_loaded": generate is not None},
                         indent=2))


if __name__ == "__main__":
    main()
