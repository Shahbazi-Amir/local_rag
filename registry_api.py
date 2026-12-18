"""Loopback-only preview of the knowledge draft registry."""

import argparse
from html import escape
import json
import os
from pathlib import Path
from urllib.parse import parse_qs
from dataclasses import asdict
import sqlite3
from wsgiref.simple_server import WSGIRequestHandler, make_server

from knowledge_registry import list_drafts
from knowledge_versions import active_versions, search_active, stage_version


class LocalRequestHandler(WSGIRequestHandler):
    def log_request(self, code="-", size="-"):
        # Don't emit user input or arbitrary paths in the server access log.
        self.log_message("HTTP %s (%s bytes)", code, size)


def local_http_boundary(app):
    """Protect every served route, including the legacy read-only endpoints."""
    import re

    def protected(environ, start_response):
        host = environ.get("HTTP_HOST", "")
        port = environ.get("SERVER_PORT", "")
        expected = {"127.0.0.1:" + port, "localhost:" + port}
        if port == "80":
            expected.update(("127.0.0.1", "localhost"))
        origin = environ.get("HTTP_ORIGIN")
        site = environ.get("HTTP_SEC_FETCH_SITE")
        allowed = (environ.get("REMOTE_ADDR") == "127.0.0.1"
                   and host in expected and re.fullmatch(r"[0-9]{1,5}", port)
                   and (origin is None or origin == "http://" + host)
                   and site in (None, "none", "same-origin"))
        def secure_start(status, headers, exc_info=None):
            names = {name.lower() for name, _ in headers}
            defaults = {
                "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff",
                "X-Frame-Options": "DENY",
                "Referrer-Policy": "no-referrer",
                # Legacy import has inline script/style; Factory supplies its stricter CSP.
                "Content-Security-Policy": "default-src 'none'; script-src 'self' 'unsafe-inline'; "
                    "style-src 'self' 'unsafe-inline'; connect-src 'self'; form-action 'self'; "
                    "base-uri 'none'; frame-ancestors 'none'",
            }
            return start_response(status, [*headers, *((name, value) for name, value in defaults.items()
                                                       if name.lower() not in names)], exc_info)
        if not allowed:
            secure_start("403 Forbidden", [("Content-Type", "application/json; charset=utf-8")])
            return [b'{"error":"local_boundary"}']
        return app(environ, secure_start)
    return protected


def application(db_path, generate=None, jobs=None, *, versions=None, witness_links=False):
    from arvan_chat import ArvanChat
    from chat_http import chat_handler
    from ingest_http import ingest_handler

    handle_chat = chat_handler(db_path, generate, witness_links=witness_links)
    handle_ingest = ingest_handler(jobs)
    def app(environ, start_response):
        method, path = environ["REQUEST_METHOD"], environ["PATH_INFO"]
        media = "application/json"
        headers = [("Cache-Control", "no-store")]
        if path == "/versions" and versions is not None:
            status, media, body = versions(environ)
        elif path in ("/import", "/api/v1/ingest", "/api/v1/ingest/cancel"):
            status, media, body = handle_ingest(environ)
        elif path in ("/chat", "/api/v1/chat"):
            status, media, body = handle_chat(environ)
        elif method != "GET":
            status, body = "405 Method Not Allowed", '{"error":"method_not_allowed"}'
            headers.append(("Allow", "GET"))
        elif path not in ("/", "/api/v1/drafts", "/api/v1/active", "/api/v1/search", "/api/v1/readiness"):
            status, body = "404 Not Found", '{"error":"not_found"}'
        elif path == "/api/v1/readiness":
            try:
                active = active_versions(db_path)
            except sqlite3.Error:
                active = None
            status = "200 OK" if active else "503 Service Unavailable"
            body = json.dumps({"ready": bool(active), "active_corpora": len(active or []),
                               "profile": "local-loopback",
                               "ingestion_configured": jobs is not None,
                               "generation_configured": generate is not None,
                               "generation_profile": "arvan-gemini" if isinstance(generate, ArvanChat)
                               else "local-explicit" if generate is not None else "unconfigured"})
        elif path == "/api/v1/search" or (path == "/" and environ.get("QUERY_STRING")):
            query = parse_qs(environ.get("QUERY_STRING", ""))
            corpus, question = query.get("corpus", [""])[0], query.get("q", [""])[0]
            if not corpus.strip() or not question.strip() or len(question) > 1024:
                status, body = "400 Bad Request", '{"error":"invalid_search"}'
            else:
                try:
                    version, hits = search_active(db_path, corpus, question)
                except LookupError:
                    status, body = "404 Not Found", '{"error":"active_corpus_unavailable"}'
                except (OSError, sqlite3.Error, ValueError):
                    status, body = "503 Service Unavailable", '{"error":"registry_unavailable"}'
                else:
                    status = "200 OK"
                    if path == "/api/v1/search":
                        body = json.dumps({"active_id": version, "hits": [
                            {"chunk": asdict(chunk), "score": score} for chunk, score in hits
                        ]}, ensure_ascii=False)
                    else:
                        media = "text/html"
                        parts = "".join(f"<li>{escape(chunk.quote)} — {escape(chunk.source)}"
                                        f":{chunk.line}</li>" for chunk, _ in hits)
                        body = ('<!doctype html><html lang="fa" dir="rtl"><meta charset="utf-8">'
                                '<title>بازیابی دانش</title><main><h1>نتایج نسخهٔ فعال</h1>'
                                f'<ul>{parts}</ul><a href="/">بازگشت</a></main></html>')
        else:
            try:
                active_ids = {row["active_id"] for row in active_versions(db_path)} if path == "/" else set()
                drafts = (active_versions(db_path) if path == "/api/v1/active"
                          else list_drafts(db_path))
            except (sqlite3.Error, ValueError):
                status, body = "503 Service Unavailable", '{"error":"registry_unavailable"}'
            else:
                status = "200 OK"
                if path == "/api/v1/active":
                    body = json.dumps({"active": drafts}, ensure_ascii=False)
                elif path == "/api/v1/drafts":
                    body = json.dumps({"drafts": drafts}, ensure_ascii=False)
                else:
                    media = "text/html"
                    rows = "".join(
                        f'<tr><td>{escape(row["corpus_id"])}</td><td dir="ltr">'
                        f'{escape(row["model_revision"])}</td><td>{row["members"]}</td>'
                        f'<td>{"فعال" if row["id"] in active_ids else "پیش‌نویس"}</td></tr>'
                        for row in drafts
                    )
                    body = ('<!doctype html><html lang="fa" dir="rtl"><meta charset="utf-8">'
                            '<meta name="viewport" content="width=device-width, initial-scale=1">'
                            '<title>پیش‌نویس‌های دانش</title>'
                            '<style>body{font:1rem system-ui;max-width:60rem;margin:3rem auto;'
                            'padding:0 1rem;color:#17233a;background:#f7f9fd}table{width:100%;'
                            'border-collapse:collapse;background:white}td,th{padding:.75rem;'
                            'text-align:start;border-bottom:1px solid #dfe5ef}</style>'
                            '<main><h1>پیش‌نویس‌های دانش</h1><a href="/chat">چت دانش محلی</a> <a href="/import">ورود اسناد</a>'
                            + (' · <a href="/versions">نسخه‌های پایلوت</a>' if versions else '') + '<form action="/">'
                            '<label>پیکره <input name="corpus" required></label> '
                            '<label>پرسش <input name="q" required maxlength="1024"></label> '
                            '<button>جست‌وجو در نسخهٔ فعال</button></form><table><thead><tr>'
                            '<th>پیکره</th><th>نسخهٔ مدل</th><th>قطعه‌ها</th><th>وضعیت</th>'
                            f'</tr></thead><tbody>{rows}</tbody></table></main></html>')
        # A browser form POST from a no-referrer document can have Origin: null.
        # Keep cross-origin referrers suppressed while preserving the local
        # origin for native forms. The local boundary still rejects null.
        if media == "text/html" and path in ("/versions", "/chat", "/import"):
            headers.append(("Referrer-Policy", "same-origin"))
        headers.append(("Content-Type", f"{media}; charset=utf-8"))
        start_response(status, headers)
        return [body.encode()]

    return app


def main(argv=None, *, owner_pilot=False, factory=False, allow_env_policy=True):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, required=True)
    sub = parser.add_subparsers(dest="command", required=True)
    stage = sub.add_parser("stage")
    stage.add_argument("--store", type=Path)
    stage.add_argument("--dense", type=Path, required=True)
    stage.add_argument("--sparse", type=Path, required=True)
    stage.add_argument("--revision", required=True)
    stage.add_argument("--dense-sha", required=True)
    stage.add_argument("--sparse-sha", required=True)
    serve = sub.add_parser("serve")
    serve.add_argument("--port", type=int, default=8765)
    backend = serve.add_mutually_exclusive_group()
    backend.add_argument("--gguf", type=Path)
    backend.add_argument("--arvan-policy", type=Path)
    serve.add_argument("--arvan-policy-sha")
    serve.add_argument("--arvan-ledger", type=Path, help="explicit existing shared cumulative ledger")
    serve.add_argument("--e5", type=Path)
    serve.add_argument("--reranker", type=Path)
    serve.add_argument("--private-quota-mib", type=int, help="Factory workspace admission limit; 256..4096 MiB")
    serve.add_argument("--local-context-candidates", type=int, choices=(5, 9), default=5,
                       help="explicit local DEV candidate pool; not a quality guarantee")
    args = parser.parse_args(argv)
    if args.command == "stage":
        row = stage_version(args.db, args.store or args.db.parent / "artifacts",
                            args.dense, args.sparse, revision=args.revision,
                          dense_sha=args.dense_sha, sparse_sha=args.sparse_sha)
        print(json.dumps(row, ensure_ascii=False))
    else:
        from contextlib import ExitStack, closing
        from functools import partial

        from light_runtime import BATCH_SIZE, SESSION, THREADS, configure_threads, configure_torch

        if allow_env_policy and not (args.gguf or args.arvan_policy or args.arvan_policy_sha):
            if policy := os.environ.get("LOCAL_RAG_ARVAN_POLICY"):
                args.arvan_policy = Path(policy)
            args.arvan_policy_sha = os.environ.get("LOCAL_RAG_ARVAN_POLICY_SHA")
        if args.local_context_candidates != 5 and not args.gguf:
            parser.error("--local-context-candidates 9 requires --gguf")
        if bool(args.arvan_policy) != bool(args.arvan_policy_sha):
            parser.error("--arvan-policy and --arvan-policy-sha are required together")
        if args.arvan_ledger is not None and not args.arvan_policy:
            parser.error("--arvan-ledger requires --arvan-policy and --arvan-policy-sha")
        if factory and not allow_env_policy and args.arvan_policy and args.arvan_ledger is None:
            parser.error("explicit Factory Arvan policy requires --arvan-ledger")
        if args.arvan_ledger is not None and not args.arvan_ledger.is_file():
            parser.error("--arvan-ledger must be an existing file")
        from factory_storage import PRIVATE_LIMIT,quota_bytes
        if args.private_quota_mib is not None and not factory:
            parser.error("--private-quota-mib requires Factory mode")
        try:
            private_limit=PRIVATE_LIMIT if args.private_quota_mib is None else quota_bytes(args.private_quota_mib)
        except ValueError:
            parser.error("--private-quota-mib must be an integer from 256 to 4096")
        configure_threads()
        local_work = partial(SESSION.work, wait=not owner_pilot)
        with ExitStack() as stack:
            generate = None
            jobs = None
            if args.e5 and not factory:
                from ingest_jobs import IngestJobs

                with local_work():
                    configure_torch()
                    from sentence_transformers import SentenceTransformer

                    embedder = SentenceTransformer(str(args.e5.resolve()), device="cpu",
                                                    local_files_only=True, trust_remote_code=False)
                jobs = IngestJobs(args.db, args.db.parent / "ingest", embedder, args.e5.name,
                                  work=local_work)
                stack.callback(jobs.close)
            if args.arvan_policy:
                from arvan_chat import load_arvan_chat

                env_ledger = os.environ.get("LOCAL_RAG_ARVAN_LEDGER")
                ledger = args.arvan_ledger or (Path(env_ledger) if env_ledger else None)
                generate = load_arvan_chat(args.arvan_policy, args.arvan_policy_sha, ledger=ledger)
                if args.arvan_ledger is not None:
                    # Explicit new Factory path may not silently start a fresh or
                    # unrelated ledger. Run_once still checks this transactionally.
                    from arvan_chat import verify_existing_chat_ledger
                    verify_existing_chat_ledger(generate.ledger, generate.canary_key)
            if args.gguf:
                from knowledge_chat import local_backend

                def load_local():
                    from factory_validation import load_pinned_gguf
                    from light_runtime import checkpoint
                    llm = stack.enter_context(closing(load_pinned_gguf(
                        args.gguf, check=checkpoint, n_ctx=2048, n_threads=THREADS,
                        n_threads_batch=THREADS, n_batch=BATCH_SIZE, n_gpu_layers=0, verbose=False,
                    )))
                    return local_backend(llm, "Qwen2-1.5B-Instruct-Q4_K_M",
                                         candidate_limit=args.local_context_candidates)

                local_generate = None
                if not factory:
                    with local_work():
                        local_generate = load_local()

                def generate(question, hits, version):
                    nonlocal local_generate
                    with local_work():
                        if local_generate is None:
                            local_generate = load_local()
                        return local_generate(question, hits, version)

                generate.local_table_context = True
                generate.local_candidate_limit = args.local_context_candidates

            params = {"handler_class": LocalRequestHandler}
            factory_jobs = None
            if factory:
                from factory_http import FactoryServer, factory_application
                from factory_jobs import FactoryJobs

                factory_jobs = FactoryJobs(args.db.parent / "factory", args.db, args.e5, work=local_work,
                                           reranker=args.reranker, private_limit=private_limit)
                stack.callback(factory_jobs.close)
                params["server_class"] = FactoryServer
            versions = None
            if owner_pilot:
                from owner_pilot import serve_foreground, version_handler

                versions = version_handler(args.db, getattr(generate, "versions", {}),
                                           before_move=factory_jobs.activation_guard if factory_jobs else None,
                                           allow_retirement=factory_jobs is not None)
            app = application(args.db, generate, jobs, versions=versions, witness_links=factory_jobs is not None)
            if factory_jobs:
                app = factory_application(factory_jobs, app, generate)
            with make_server("127.0.0.1", args.port, local_http_boundary(app), **params) as server:
                if owner_pilot:
                    serve_foreground(server, "/" if factory else "/versions")
                else:
                    server.serve_forever()


if __name__ == "__main__":
    main()
