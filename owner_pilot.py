"""Disposable localhost pilot for owner evaluation of the public snapshot."""

import argparse
from contextlib import contextmanager
import fcntl
from hashlib import sha256
from html import escape
import json
import re
from pathlib import Path
import signal
import sqlite3
from urllib.parse import parse_qs, urlencode
from secrets import compare_digest, token_urlsafe

from knowledge_registry import list_drafts
from knowledge_versions import active_versions, move_active, stage_version, retirement_preview

ROOT = Path(__file__).resolve().parent
DB = "registry.sqlite3"
POLICY = "chat-policy.json"
MARKER = "pilot.json"
SCHEMA = "local-rag-owner-pilot.v1"


def experimental_review(_row, _rollback):
    return "owner evaluation in disposable public pilot"


def read_manifest(workspace):
    config = json.loads((workspace / MARKER).read_bytes())
    if config.get("schema") != SCHEMA or not (workspace / DB).is_file():
        raise ValueError("a prepared disposable pilot workspace is required")
    return config


def prepare(workspace, artifacts, policy, policy_sha, revision):
    raw_policy = policy.read_bytes()
    if sha256(raw_policy).hexdigest() != policy_sha:
        raise ValueError("pilot policy SHA-256 mismatch")
    data = json.loads((ROOT / "docs/reports/execution/2026-12-15_073_ARVAN.json").read_bytes())
    expected = data["version_id"]
    if expected not in json.loads(raw_policy)["approved_versions"]:
        raise ValueError("policy does not cover the public pilot snapshot")
    pins = data["preflight"]["snapshot_sha256"]
    workspace.mkdir(mode=0o700, parents=True)
    draft = stage_version(workspace / DB, workspace / "artifacts", artifacts / "dense.zip",
                          artifacts / "sparse.json", revision=revision, dense_sha=pins["dense.zip"],
                          sparse_sha=pins["sparse.json"])
    if draft["id"] != expected:
        raise ValueError("unexpected public snapshot version")
    move_active(workspace / DB, expected, None, experimental_review)
    (workspace / POLICY).write_bytes(raw_policy)
    _write_manifest(workspace, policy_sha)
    return draft


def _write_manifest(workspace, policy_sha):
    with (workspace / MARKER).open("x") as stream:
        json.dump({"schema": SCHEMA, "policy_sha256": policy_sha}, stream)


def restore_copy(workspace, destination):
    from tempfile import TemporaryDirectory
    from knowledge_restore import RestoreSource, export_active, restore_active_set, retirement_head, identity_head

    config = read_manifest(workspace)
    policy = (workspace / POLICY).read_bytes()
    if sha256(policy).hexdigest() != config["policy_sha256"]:
        raise ValueError("pilot policy SHA-256 mismatch")
    db = workspace / DB
    destination.parent.mkdir(parents=True, exist_ok=True)
    with own_workspace(workspace), TemporaryDirectory(dir=destination.parent) as temp:
        sources = []
        for i, row in enumerate(active_versions(db)):
            corpus, folder = row["corpus_id"], Path(temp) / str(i)
            head = retirement_head(db, corpus)
            identity = identity_head(db, corpus)
            digest = export_active(db, corpus, folder)
            sources.append(RestoreSource(folder, digest, head, experimental_review, identity))
        restore_active_set(sources, destination)
    (destination / POLICY).write_bytes(policy)
    _write_manifest(destination, config["policy_sha256"])


@contextmanager
def own_workspace(workspace):
    with (workspace / ".pilot.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise RuntimeError("this pilot workspace is already in use") from exc
        yield


def serve_foreground(server, entry="/versions"):
    stopping = False

    def stop(_signum, _frame):
        nonlocal stopping
        stopping = True

    signals = (signal.SIGINT, signal.SIGTERM)
    previous = {sig: signal.signal(sig, stop) for sig in signals}
    try:
        server.timeout = 0.5
        print(f"http://127.0.0.1:{server.server_port}{entry}", flush=True)
        while not stopping:
            server.handle_request()
    finally:
        for sig, handler in previous.items():
            signal.signal(sig, handler)


def version_handler(db, approved_versions, *, before_move=None, allow_retirement=False):
    token = token_urlsafe(24)

    def render(message=""):
        active = {row["corpus_id"]: row["active_id"] for row in active_versions(db)} if db.exists() else {}
        rows = []
        for item in list_drafts(db) if db.exists() else []:
            identifier, corpus = item["id"], item["corpus_id"]
            current = active.get(corpus, "")
            chat = "/chat?" + urlencode({"corpus": corpus})
            fields = f'<input type="hidden" name="token" value="{token}"><input type="hidden" name="id" value="{identifier}"><input type="hidden" name="expected" value="{current}">'
            actions = (f'<a href="{escape(chat)}">چت</a>' if current == identifier else
                       f'<form method="post">{fields}<button name="operation" value="confirm">فعال‌سازی آزمایشی</button> '
                       '<button name="operation" value="rollback">بازگشت آزمایشی</button></form>')
            if allow_retirement and current and current != identifier:
                preview_url = "/versions?" + urlencode({"retire": identifier, "expected": current})
                actions += f' <a href="{escape(preview_url, quote=True)}">بررسی بازنشستگی منابع حذف‌شده</a>'
            rows.append(f'<tr><td>{escape(corpus)}</td><td dir="ltr"><code title="{identifier}">{identifier[:12]}</code></td>'
                        f'<td>{item["members"]}</td><td>{"فعال" if current == identifier else "غیرفعال"}</td>'
                        f'<td>{"مجاز" if identifier in approved_versions else "فاقد سیاست ارسال"}</td><td>{actions}</td></tr>')
        return ('<!doctype html><html dir="rtl" lang="fa"><meta charset="utf-8">'
                '<meta name="viewport" content="width=device-width, initial-scale=1"><title>نسخه‌های پایلوت</title>'
                '<style>body{font:1rem system-ui;max-width:65rem;margin:2rem auto;padding:0 1rem;color:#17233a}'
                'td,th{padding:.6rem;border-bottom:1px solid #ddd;text-align:start}button{font:inherit}</style>'
                '<main><h1>نسخه‌های پایلوت</h1><p><a href="/import">ورود دانش</a> · '
                '<a href="/api/v1/readiness">وضعیت سرویس</a></p>'
                '<p>این رجیستر موقت برای بررسی مالک است. برای ارسال به Gemini، نسخه و شاهد باید در سیاست ارسال پین باشند.</p>'
                + (f'<p role="status">{escape(message)}</p>' if message else "")
                + '<table><thead><tr><th>پیکره</th><th>نسخه</th><th>قطعه‌ها</th><th>وضعیت</th><th>ارسال</th><th>عملیات</th>'
                '</tr></thead><tbody>' + "".join(rows) + '</tbody></table></main></html>')

    def render_retirement(plan):
        rows = "".join(f'<li>{escape(name)} — <code dir="ltr">{escape(digest)}</code></li>'
                       for name, _, digest in plan["removed"])
        aliases = "".join(f'<li>{escape(key)}</li>' for key in plan["retired_lineages"])
        hashes = "".join(f'<li><code dir="ltr">{escape(digest)}</code></li>' for digest in plan["retired_hashes"])
        fields = {"token": token, "id": plan["target_id"], "expected": plan["previous_id"],
                  "operation": "retire-removed", "preview": plan["sha256"]}
        inputs = "".join(f'<input type="hidden" name="{key}" value="{escape(value, quote=True)}">'
                         for key, value in fields.items())
        return ('<!doctype html><html dir="rtl" lang="fa"><meta charset="utf-8">'
                '<title>بازنشستگی منابع</title><main><h1>بازنشستگی منابع حذف‌شده</h1>'
                f'<p>پیکره: {escape(plan["corpus_id"])}</p>'
                f'<p>منابع فعلی که از نسخه مقصد حذف شده‌اند:</p><ul>{rows}</ul>'
                f'<p>هویت‌های مرتبط ثبت‌شده ({len(plan["retired_lineages"])}):</p><ul>{aliases}</ul>'
                f'<p>تمام هش‌های مرتبط ({len(plan["retired_hashes"])}):</p><ul>{hashes}</ul>'
                '<p>این عملیات در همان پیکره مانع فعال‌سازی یا بازگشت نسخه‌های حاوی '
                'این هش‌ها و lineageهای ثبت‌شده می‌شود. فایل اصلی، نسخه‌های قدیمی، '
                'نسخه پشتیبان و رکوردهای غیرفعال فیزیکی پاک نمی‌شوند. '
                'تشخیص محتوای تغییرنام‌یافته و تغییر بایت بدون lineage ثبت‌شده تضمین نیست.</p>'
                '<form method="post" action="/versions">' + inputs +
                '<label><input type="checkbox" name="ack" value="retire" required>'
                ' منع بازگشت منابع فهرست‌شده را تأیید می‌کنم.</label> '
                '<button type="submit">فعال‌سازی همراه بازنشستگی</button></form>'
                '<a href="/versions">انصراف</a></main></html>')

    def handle(environ):
        if environ.get("HTTP_HOST", "").split(":")[0] not in ("127.0.0.1", "localhost"):
            return "403 Forbidden", "text/plain", "فقط دسترسی محلی مجاز است."
        method = environ["REQUEST_METHOD"]
        try:
            if method == "GET":
                query = parse_qs(environ.get("QUERY_STRING", ""), keep_blank_values=True, max_num_fields=2)
                if query:
                    if not allow_retirement or set(query) != {"retire", "expected"} or any(len(x) != 1 for x in query.values()):
                        raise ValueError("retirement preview not available")
                    target, expected = query["retire"][0], query["expected"][0]
                    if before_move is not None:
                        before_move(target, expected, False)
                    return "200 OK", "text/html", render_retirement(retirement_preview(db, target, expected))
                return "200 OK", "text/html", render()
            if method != "POST":
                return "405 Method Not Allowed", "text/plain", "روش درخواست پشتیبانی نمی‌شود."
            size = int(environ.get("CONTENT_LENGTH") or "0")
            if not 0 < size <= 1024:
                raise ValueError("request size")
            raw = environ["wsgi.input"].read(size)
            if len(raw) != size:
                raise ValueError("incomplete form")
            data = parse_qs(raw.decode(), keep_blank_values=True, max_num_fields=6)
            if not compare_digest(data.get("token", [""])[0].encode(), token.encode()):
                return "403 Forbidden", "text/plain", "درخواست محلی معتبر نیست."
            if any(len(x) != 1 for x in data.values()) or not {"token", "id", "expected", "operation"} <= set(data):
                raise ValueError("form fields")
            operation = data["operation"][0]
            pin = None
            if operation == "retire-removed":
                if (not allow_retirement or set(data) != {"token", "id", "expected", "operation", "preview", "ack"}
                        or data["ack"] != ["retire"]):
                    raise ValueError("retirement requires explicit acknowledgement")
                pin = data["preview"][0]
            elif operation not in ("confirm", "rollback") or set(data) != {"token", "id", "expected", "operation"}:
                raise ValueError("operation")
            if before_move is not None:
                before_move(data["id"][0], data["expected"][0] or None, operation == "rollback")
            move_active(db, data["id"][0], data["expected"][0] or None, experimental_review,
                        rollback=operation == "rollback", retire_removed_pin=pin)
            return "200 OK", "text/html", render("نسخهٔ فعال پایلوت تغییر کرد.")
        except ValueError:
            return "409 Conflict", "text/html", render("تغییر نسخه انجام نشد. وضعیت تازه و صلاحیت بازگشت را بررسی کنید.")
        except (OSError, sqlite3.Error):
            return "503 Service Unavailable", "text/plain", "رجیستر پایلوت در دسترس نیست."

    return handle


def main():
    import os
    from registry_api import main as registry_main

    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    init = actions.add_parser("prepare")
    init.add_argument("--workspace", type=Path, required=True)
    init.add_argument("--artifacts", type=Path, default=ROOT / ".m00-runtime/lr01-scale-050/execution")
    init.add_argument("--policy", type=Path, required=True)
    init.add_argument("--policy-sha", required=True)
    init.add_argument("--revision", default="c007d7ef6fd86656326059b28395a7a03a7c5846")
    start = actions.add_parser("start")
    start.add_argument("--workspace", type=Path, required=True)
    start.add_argument("--e5", type=Path, required=True)
    start.add_argument("--port", type=int, default=8765)
    start.add_argument("--factory", action="store_true", help="use Document Factory with lazy knowledge indexing")
    factory = actions.add_parser("factory", help="isolated document factory; external generation only with explicit approved policy and ledger")
    factory.add_argument("--workspace", type=Path, required=True)
    factory.add_argument("--e5", type=Path)
    factory.add_argument("--reranker", type=Path)
    backend = factory.add_mutually_exclusive_group()
    backend.add_argument("--gguf", type=Path)
    backend.add_argument("--arvan-policy", type=Path, help="explicit approved external policy; default is offline")
    factory.add_argument("--arvan-policy-sha", help="trusted SHA-256 of the approved policy")
    factory.add_argument("--arvan-ledger", type=Path, help="existing shared cumulative ledger (never create a new ledger)")
    factory.add_argument("--local-context-candidates", type=int, choices=(5, 9), default=5)
    factory.add_argument("--port", type=int, default=8765)
    factory.add_argument("--private-quota-mib", type=int, default=256,
                         help="explicit local workspace admission limit, 256..4096 MiB; default 256")
    retention = actions.add_parser("audit-orphans", help="offline audit of unreferenced Factory artifacts")
    retention.add_argument("--workspace", type=Path, required=True)
    retention.add_argument("--older-than-ns", type=int, required=True)
    retention.add_argument("--apply-preview", help="explicit SHA256 of an unchanged audit; default is read-only")
    backup = actions.add_parser("backup-factory", help="offline private full Factory workspace backup")
    backup.add_argument("--workspace", type=Path, required=True)
    backup.add_argument("--destination", type=Path, required=True)
    restore = actions.add_parser("restore-factory", help="restore full Factory with independently pinned current authorization")
    restore.add_argument("--backup", type=Path, required=True)
    restore.add_argument("--destination", type=Path, required=True)
    restore.add_argument("--authorization", type=Path, required=True)
    restore.add_argument("--signature", type=Path, required=True)
    restore.add_argument("--allowed-signers", type=Path, required=True)
    restore.add_argument("--authorization-sha", required=True)
    restore.add_argument("--signer-policy-sha", required=True)
    restore.add_argument("--restore-policy-sha", required=True)
    restore.add_argument("--principal", required=True)
    copy = actions.add_parser("restore-copy")
    copy.add_argument("--workspace", type=Path, required=True)
    copy.add_argument("--destination", type=Path, required=True)
    args = parser.parse_args()
    if args.action == "prepare":
        print(json.dumps(prepare(args.workspace, args.artifacts, args.policy, args.policy_sha, args.revision)))
    elif args.action == "backup-factory":
        from factory_workspace import backup_factory
        print(json.dumps(backup_factory(args.workspace, args.destination)))
    elif args.action == "restore-factory":
        from factory_workspace import restore_factory
        print(json.dumps(restore_factory(
            args.backup, args.destination, args.authorization, args.signature, args.allowed_signers,
            authorization_sha=args.authorization_sha, signer_policy_sha=args.signer_policy_sha,
            principal=args.principal, restore_policy_sha=args.restore_policy_sha)))
    elif args.action == "restore-copy":
        restore_copy(args.workspace, args.destination)
    elif args.action == "audit-orphans":
        from knowledge_versions import orphan_retention_preview, apply_orphan_retention
        workspace = args.workspace
        marker = workspace / "factory-pilot.json"
        if (workspace.is_symlink() or marker.is_symlink()
                or not marker.is_file()
                or json.loads(marker.read_text()) != {"schema": "local-rag-factory-pilot.v1"}):
            raise ValueError("a dedicated factory workspace is required")
        db, store = workspace / DB, workspace / "factory" / "artifacts"
        if not db.is_file() or db.is_symlink() or store.is_symlink() or not store.is_dir():
            raise ValueError("a staged factory registry and artifact store are required")
        if (workspace / "factory").is_symlink():
            raise ValueError("factory directory must not be a symlink")
        with own_workspace(workspace):
            if args.apply_preview is None:
                result = orphan_retention_preview(db, store, older_than_ns=args.older_than_ns)
            else:
                result = apply_orphan_retention(db, store, older_than_ns=args.older_than_ns,
                                                preview_sha=args.apply_preview)
            print(json.dumps({**result, "applied": args.apply_preview is not None}, ensure_ascii=False))
    elif args.action == "factory":
        from factory_storage import quota_bytes
        try:
            quota_bytes(args.private_quota_mib)
        except ValueError:
            parser.error("--private-quota-mib must be an integer from 256 to 4096")
        if args.local_context_candidates != 5 and not args.gguf:
            parser.error("--local-context-candidates 9 requires --gguf")
        arvan_args = (args.arvan_policy, args.arvan_policy_sha, args.arvan_ledger)
        if any(arvan_args):
            if not all(arvan_args):
                parser.error("--arvan-policy, --arvan-policy-sha and --arvan-ledger are required together")
            if not args.e5:
                parser.error("explicit Factory Arvan mode requires --e5")
            if not re.fullmatch(r"[a-f0-9]{64}", args.arvan_policy_sha):
                parser.error("--arvan-policy-sha must be a lowercase SHA-256")
            if not args.arvan_policy.is_file() or not args.arvan_ledger.is_file():
                parser.error("approved policy and existing cumulative ledger must be files")
        if args.workspace.is_symlink():
            raise ValueError("factory workspace must not be a symlink")
        args.workspace.mkdir(mode=0o700, parents=True, exist_ok=True)
        marker = args.workspace / "factory-pilot.json"
        if marker.is_symlink() or (not marker.exists() and any(p.name != ".pilot.lock" for p in args.workspace.iterdir())):
            raise ValueError("use a new dedicated factory workspace")
        if marker.exists() and json.loads(marker.read_text()) != {"schema": "local-rag-factory-pilot.v1"}:
            raise ValueError("invalid factory workspace marker")
        os.environ["LOCAL_RAG_PILOT_PRESSURE"] = "1"
        with own_workspace(args.workspace):
            marker = args.workspace / "factory-pilot.json"
            if marker.is_symlink():
                raise ValueError("invalid factory workspace marker")
            if not marker.exists():
                if any(p.name != ".pilot.lock" for p in args.workspace.iterdir()):
                    raise ValueError("use a new dedicated factory workspace")
                with marker.open("x", encoding="utf-8") as stream:
                    json.dump({"schema": "local-rag-factory-pilot.v1"}, stream)
            elif json.loads(marker.read_text()) != {"schema": "local-rag-factory-pilot.v1"}:
                raise ValueError("invalid factory workspace marker")
            command = ["--db", str(args.workspace / DB), "serve", "--port", str(args.port),
                       "--private-quota-mib", str(args.private_quota_mib)]
            if args.e5:
                command += ["--e5", str(args.e5)]
            if args.gguf:
                command += ["--gguf", str(args.gguf), "--local-context-candidates", str(args.local_context_candidates)]
            if args.reranker:
                command += ["--reranker", str(args.reranker)]
            if args.arvan_policy:
                command += ["--arvan-policy", str(args.arvan_policy),
                            "--arvan-policy-sha", args.arvan_policy_sha,
                            "--arvan-ledger", str(args.arvan_ledger)]
            registry_main(command, owner_pilot=True, factory=True, allow_env_policy=False)
    else:
        config = read_manifest(args.workspace)
        os.environ["LOCAL_RAG_PILOT_PRESSURE"] = "1"
        with own_workspace(args.workspace):
            registry_main(["--db", str(args.workspace / DB), "serve", "--port", str(args.port),
                           "--e5", str(args.e5), "--arvan-policy", str(args.workspace / POLICY),
                           "--arvan-policy-sha", config["policy_sha256"]], owner_pilot=True, factory=args.factory)


if __name__ == "__main__":
    main()
