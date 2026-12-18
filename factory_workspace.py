"""Offline, private Factory workspace backup, with independently pinned restore authority.

A backup retains historical documents and receipts (not a deletion or release
operation). Never put the backup or its authority material in the repository.
"""
from contextlib import closing, contextmanager
from hashlib import file_digest, sha256
import json
from pathlib import Path
import re
import shutil
import sqlite3
import stat

from factory_storage import MAX_PRIVATE_LIMIT, DISK_RESERVE
from knowledge_restore import _identity_digest, _retirement_digest, _retirement_ledger, _history
from knowledge_versions import _identity_edges, _load_active
from release_trust import _verified_document

SCHEMA = "factory-workspace-backup.v1"
AUTH_SCHEMA = "factory-workspace-restore.v1"
NAMESPACE = "local-rag-factory-restore-v1"
MARKER = "factory-pilot.json"
DB = "registry.sqlite3"
CACHE = "factory/embedding.sqlite3"
OWNER = "factory/artifacts/.registry-owner"
MANIFEST = "backup-manifest.json"
BACKUP_MARKER = "backup-factory-marker.json"
MAX_FILES = 50_000
MAX_MANIFEST = 32 * 1024**2
HEX = r"[a-f0-9]{64}"
ID = r"[a-f0-9]{32,64}"
EXT = r"(?:txt|md|markdown|html|htm|csv|pdf|docx)"
DIRS = re.compile(rf"factory(?:/(?:corpora|memberships|artifacts|docs(?:/{ID})?|jobs(?:/{ID}(?:/archive-[0-9]+(?:/members)?)?)?))?")
FILES = re.compile(rf"(?:{MARKER.replace('.', r'[.]')}|{DB.replace('.', r'[.]')}|factory/(?:embedding[.]sqlite3|corpora/[a-z][a-z0-9_-]{{0,62}}[.]json|memberships/{HEX}[.]json|artifacts/{HEX}[.](?:zip|json)|docs/{ID}/(?:doc[.]json|[0-9]+[.](?:md|json))|jobs/{ID}/(?:job[.]json|source-{ID}[.](?:{EXT}|zip)|archive-[0-9]+/(?:manifest[.]json|members/{HEX}[.]{EXT}))))")
TRANSIENT = {".pilot.lock", "factory/artifacts/.store.lock", OWNER,
             *(DB + s for s in ("-wal", "-shm", "-journal")),
             *(CACHE + s for s in ("-wal", "-shm", "-journal"))}


def _pin(value):
    return isinstance(value, str) and re.fullmatch(HEX, value) is not None


def _digest(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def _canonical(data):
    return json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def _regular(path):
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise ValueError(f"unsafe workspace file: {path.name}")
    return info


def _directory(path):
    if not stat.S_ISDIR(path.lstat().st_mode):
        raise ValueError("unsafe workspace directory")


def _scan(root, *, source):
    """Reject unknown entries, symlinks, hardlinks and partially published files."""
    _directory(root)
    dirs, files, total = [], {}, 0
    for path in sorted(root.rglob("*")):
        name = path.relative_to(root).as_posix()
        if len(dirs) + len(files) >= MAX_FILES:
            raise ValueError("workspace entry limit")
        if stat.S_ISDIR(path.lstat().st_mode):
            if not DIRS.fullmatch(name):
                raise ValueError(f"unexpected workspace directory: {name}")
            dirs.append(name)
            continue
        info = _regular(path)
        if source and name in TRANSIENT:
            continue
        if not source and name == MANIFEST:
            continue
        if not FILES.fullmatch(name) and not (not source and name == BACKUP_MARKER):
            raise ValueError(f"unexpected workspace file: {name}")
        total += info.st_size
        if total > MAX_PRIVATE_LIMIT:
            raise ValueError("workspace backup exceeds 4096 MiB")
        files[name] = info.st_size
    return dirs, files, total


def _fresh(parent, destination, amount):
    if destination.exists() or destination.is_symlink():
        raise FileExistsError("destination must not exist")
    _directory(parent)
    if shutil.disk_usage(parent).free < amount + DISK_RESERVE:
        raise ValueError("insufficient backup/restore disk headroom")


@contextmanager
def _new_directory(destination):
    destination.mkdir(mode=0o700)
    try:
        yield
    except BaseException:
        shutil.rmtree(destination)
        raise


def _copy(source, target):
    _regular(source)
    with source.open("rb") as inp, target.open("xb") as out:
        target.chmod(0o600)
        shutil.copyfileobj(inp, out, length=1024**2)


def _sqlite_copy(source, destination):
    _regular(source)
    with closing(sqlite3.connect(source.resolve().as_uri() + "?mode=ro", uri=True)) as inp:
        with closing(sqlite3.connect(destination)) as out:
            destination.chmod(0o600)
            inp.backup(out)
            out.execute("PRAGMA journal_mode=DELETE")
            _integrity(out)


def _integrity(db):
    if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
        raise ValueError("workspace database integrity failure")


def _table(db, table):
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone()


def _marker(root, name=MARKER):
    path = root / name
    _regular(path)
    if json.loads(path.read_bytes()) != {"schema": "local-rag-factory-pilot.v1"}:
        raise ValueError("dedicated Factory workspace required")


def _rebase(root, old, new):
    """Rebase only registry-owned, receipt-pinned artifact paths; no external stores."""
    db_path = root / DB
    if not db_path.exists():
        return
    with closing(sqlite3.connect(db_path)) as db, db:
        _integrity(db)
        if not _table(db, "knowledge_versions_v1"):
            return
        rows = db.execute("SELECT v.id,v.dense,v.sparse,d.receipt FROM knowledge_versions_v1 v "
                          "LEFT JOIN knowledge_drafts_v1 d ON d.id=v.id").fetchall()
        pins = {}
        for ident, dense, sparse, encoded in rows:
            if not encoded or sha256(encoded.encode()).hexdigest() != ident:
                raise ValueError("invalid version receipt")
            receipt = json.loads(encoded)
            targets = []
            for value, key, ext in ((dense, "dense_sha256", "zip"), (sparse, "sparse_sha256", "json")):
                pin = receipt[key]
                if not _pin(pin):
                    raise ValueError("invalid artifact digest")
                relative = Path("factory/artifacts") / f"{pin}.{ext}"
                expected = str(old / relative) if old is not None else relative.as_posix()
                if value != expected:
                    raise ValueError("nonportable or foreign artifact path")
                if relative not in pins:
                    _regular(root / relative)
                    pins[relative] = _digest(root / relative)
                if pins[relative] != pin:
                    raise ValueError("workspace artifact digest mismatch")
                targets.append(str(new / relative) if new is not None else relative.as_posix())
            db.execute("UPDATE knowledge_versions_v1 SET dense=?,sparse=? WHERE id=?", (*targets, ident))


def _states(root):
    """Read heads from a locally rebound copy, validating every active index."""
    corpora = {}
    for path in (root / "factory/corpora").glob("*.json"):
        row = json.loads(path.read_bytes())
        if row["id"] != path.stem:
            raise ValueError("corpus metadata mismatch")
        corpora[path.stem] = None
    if not (root / DB).exists():
        return {key: {"active": None, "identity": _identity_digest(key, []),
                      "retirement": _retirement_digest(key, {"lineage": [], "sha": []})}
                for key in sorted(corpora)}
    with closing(sqlite3.connect((root / DB).resolve().as_uri() + "?mode=ro", uri=True)) as db:
        for table in ("knowledge_versions_v1", "knowledge_active_v1", "knowledge_events_v1",
                      "knowledge_retired_sources_v1", "knowledge_retired_lineage_v1", "knowledge_identity_edges_v1"):
            if _table(db, table):
                for corpus, in db.execute(f"SELECT DISTINCT corpus FROM {table}"):
                    corpora.setdefault(corpus, None)
        if _table(db, "knowledge_active_v1"):
            corpora.update(db.execute("SELECT corpus,id FROM knowledge_active_v1"))
        result = {}
        for corpus, active in sorted(corpora.items()):
            if active is not None:
                ident, dense, _ = _load_active(db, corpus)
                if ident != active:
                    raise ValueError("active version mismatch")
                edges = _history(db, corpus, ident, dense)
            else:
                edges = [list(row) for row in sorted(_identity_edges(db, corpus))]
            result[corpus] = {"active": active, "identity": _identity_digest(corpus, edges),
                              "retirement": _retirement_digest(corpus, _retirement_ledger(db, corpus))}
        return result


def _validate_metadata(root):
    from factory_jobs import ACTIVE_PHASES, read_json
    from factory_validation import verify_private_file
    factory = root / "factory"
    # Do not let startup silently recover an interrupted job in the backup.
    staged = {}
    for path in (factory / "jobs").glob("*/job.json"):
        job = read_json(path)
        if job["id"] != path.parent.name or job["phase"] in ACTIVE_PHASES:
            raise ValueError("unfinished or invalid Factory job")
        if job["kind"] == "index" and job["phase"] == "staged":
            staged.setdefault((job["corpus"], job["draft"]["id"]), []).append(job["membership"])
        for upload in job.get("uploads", []):
            verify_private_file(factory, (path.parent / upload["stored"]).relative_to(factory),
                                upload["sha256"])
    for path in (factory / "docs").glob("*/doc.json"):
        doc = read_json(path)
        if doc["id"] != path.parent.name:
            raise ValueError("document metadata mismatch")
        verify_private_file(factory, doc["stored"], doc["source"]["sha256"])
        for side in path.parent.glob("[0-9]*.json"):
            revision = read_json(side)
            verify_private_file(factory, side.with_suffix(".md").relative_to(factory),
                                revision["markdown_sha256"])
        current = path.parent / f'{doc["revision"]}.json'
        if _digest(current) != doc["sidecar_sha256"]:
            raise ValueError("current document revision mismatch")
    # Guard all saved memberships, including inactive versions.
    for path in (factory / "memberships").glob("*.json"):
        for doc, ref in read_json(path).items():
            if not re.fullmatch(ID, doc) or type(ref["revision"]) is not int or ref["revision"] < 0:
                raise ValueError("invalid membership reference")
            side = factory / "docs" / doc / f'{ref["revision"]}.json'
            if _digest(side) != ref["sha256"]:
                raise ValueError("membership revision mismatch")
    if (root / DB).exists():
        with closing(sqlite3.connect((root / DB).resolve().as_uri() + "?mode=ro", uri=True)) as db:
            if _table(db, "knowledge_active_v1"):
                for corpus, ident in db.execute("SELECT corpus,id FROM knowledge_active_v1"):
                    membership = read_json(factory / "memberships" / f"{ident}.json")
                    if membership not in staged.get((corpus, ident), []):
                        raise ValueError("active Factory membership has no staged job")
    for folder in ("jobs", "docs", "corpora", "memberships"):
        _directory(factory / folder)


def backup_factory(workspace, destination):
    """Create a new private directory while holding the same lock as Factory."""
    from owner_pilot import own_workspace
    workspace = Path(workspace)
    _directory(workspace)
    _marker(workspace)
    lock = workspace / ".pilot.lock"
    if lock.exists() or lock.is_symlink():
        _regular(lock)
    with own_workspace(workspace):
        return _backup_locked(workspace, Path(destination))


def _backup_locked(workspace, destination):
    workspace, destination = Path(workspace), Path(destination)
    _directory(workspace)
    workspace = workspace.resolve()
    if destination.resolve().is_relative_to(workspace):
        raise ValueError("backup must be outside the workspace")
    _marker(workspace)
    dirs, files, total = _scan(workspace, source=True)
    if (workspace / OWNER).exists() and (workspace / OWNER).read_text() != str(workspace / DB):
        raise ValueError("artifact store belongs to a different registry")
    # SQLite backup may fold committed WAL pages into the resulting database.
    # Include journal/WAL sizes in admission rather than underestimating disk use.
    journal_bytes = sum(_regular(workspace / name).st_size for name in TRANSIENT
                        if name.endswith(("-wal", "-journal")) and (workspace / name).exists())
    _fresh(destination.parent, destination, total + journal_bytes)
    with _new_directory(destination):
        for name in dirs:
            (destination / name).mkdir(mode=0o700)
        for name in files:
            if name == MARKER:
                _copy(workspace / name, destination / BACKUP_MARKER)
            elif name in (DB, CACHE):
                _sqlite_copy(workspace / name, destination / name)
            else:
                _copy(workspace / name, destination / name)
        # Rebind to the backup temporarily for validation; then make it portable.
        _rebase(destination, workspace, destination.resolve())
        _validate_metadata(destination)
        states = _states(destination)
        _rebase(destination, destination.resolve(), None)
        dirs, files, total = _scan(destination, source=False)
        manifest = {"schema": SCHEMA, "directories": dirs, "files": {
            name: {"bytes": size, "sha256": _digest(destination / name)}
            for name, size in files.items()}, "states": states}
        raw = _canonical(manifest)
        if len(raw) > MAX_MANIFEST:
            raise ValueError("workspace manifest size limit")
        with (destination / MANIFEST).open("xb") as out:
            (destination / MANIFEST).chmod(0o600)
            out.write(raw)
    return {"manifest_sha256": sha256(raw).hexdigest(),
            "states_sha256": sha256(_canonical(states)).hexdigest(), "files": len(files), "bytes": total}


def restore_factory(backup, destination, authorization, signature, allowed_signers, *,
                    authorization_sha, signer_policy_sha, principal, restore_policy_sha):
    """Restore only the specific CURRENT signed authorization pinned outside the backup."""
    backup, destination = Path(backup), Path(destination)
    _directory(backup)
    for path in (authorization, signature, allowed_signers):
        if Path(path).resolve().is_relative_to(backup.resolve()):
            raise ValueError("restore authority must be outside the backup")
        if _regular(Path(path)).st_size > MAX_MANIFEST:
            raise ValueError("restore authority size limit")
    if not all(map(_pin, (authorization_sha, signer_policy_sha, restore_policy_sha))):
        raise ValueError("independently trusted restore pins required")
    evidence = _verified_document(Path(authorization), Path(signature), Path(allowed_signers),
                                  review_sha=authorization_sha, signer_policy_sha=signer_policy_sha,
                                  principal=principal, namespace=NAMESPACE)
    if (set(evidence) != {"schema", "policy_sha256", "reviewer_principal", "manifest_sha256", "states_sha256"}
            or evidence["schema"] != AUTH_SCHEMA or evidence["policy_sha256"] != restore_policy_sha
            or not all(_pin(evidence[key]) for key in ("manifest_sha256", "states_sha256"))):
        raise ValueError("invalid signed Factory restore authorization")
    if destination.resolve().is_relative_to(backup.resolve()):
        raise ValueError("destination must be outside the backup")
    path = backup / MANIFEST
    if _regular(path).st_size > MAX_MANIFEST:
        raise ValueError("workspace manifest size limit")
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != evidence["manifest_sha256"]:
        raise ValueError("backup is not the currently authorized manifest")
    manifest = json.loads(raw)
    if (set(manifest) != {"schema", "files", "directories", "states"} or manifest["schema"] != SCHEMA
            or sha256(_canonical(manifest["states"])).hexdigest() != evidence["states_sha256"]):
        raise ValueError("invalid authorized workspace manifest")
    dirs, files, total = _scan(backup, source=False)
    if dirs != manifest["directories"] or set(files) != set(manifest["files"]):
        raise ValueError("backup tree does not match manifest")
    if BACKUP_MARKER not in files or MARKER in files:
        raise ValueError("missing Factory marker")
    _fresh(destination.parent, destination, total)
    from owner_pilot import own_workspace
    with _new_directory(destination), own_workspace(destination):
        # Publish marker LAST, making incomplete restores unstartable.
        for name in dirs:
            (destination / name).mkdir(mode=0o700)
        for name, size in files.items():
            ref = manifest["files"][name]
            if ref["bytes"] != size or not _pin(ref["sha256"]):
                raise ValueError("backup file metadata mismatch")
            if name == BACKUP_MARKER:
                if _digest(backup / name) != ref["sha256"]:
                    raise ValueError("backup marker digest mismatch")
                _marker(backup, BACKUP_MARKER)
                continue
            _copy(backup / name, destination / name)
            if _digest(destination / name) != ref["sha256"]:
                raise ValueError("backup file digest mismatch")
        _rebase(destination, None, destination.resolve())
        _validate_metadata(destination)
        if _states(destination) != manifest["states"]:
            raise ValueError("restored active/identity/retirement heads mismatch")
        if (destination / "factory/artifacts").is_dir():
            with (destination / OWNER).open("x") as stream:
                (destination / OWNER).chmod(0o600)
                stream.write(str(destination.resolve() / DB))
        if (destination / CACHE).exists():
            with closing(sqlite3.connect(destination / CACHE)) as db:
                _integrity(db)
        _copy(backup / BACKUP_MARKER, destination / MARKER)
        if _digest(destination / MARKER) != manifest["files"][BACKUP_MARKER]["sha256"]:
            raise ValueError("backup marker digest mismatch")
        _marker(destination)
    return {"manifest_sha256": evidence["manifest_sha256"], "states_sha256": evidence["states_sha256"],
            "files": len(files), "bytes": total}
