"""Loopback-only preview of the knowledge draft registry."""

import argparse
from html import escape
import json
from pathlib import Path
import sqlite3
from wsgiref.simple_server import make_server

from knowledge_registry import list_drafts
from knowledge_versions import active_versions, stage_version


def application(db_path):
    def app(environ, start_response):
        method, path = environ["REQUEST_METHOD"], environ["PATH_INFO"]
        media = "application/json"
        headers = [("Cache-Control", "no-store")]
        if method != "GET":
            status, body = "405 Method Not Allowed", '{"error":"method_not_allowed"}'
            headers.append(("Allow", "GET"))
        elif path not in ("/", "/api/v1/drafts", "/api/v1/active"):
            status, body = "404 Not Found", '{"error":"not_found"}'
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
                            '<main><h1>پیش‌نویس‌های دانش</h1><table><thead><tr>'
                            '<th>پیکره</th><th>نسخهٔ مدل</th><th>قطعه‌ها</th><th>وضعیت</th>'
                            f'</tr></thead><tbody>{rows}</tbody></table></main></html>')
        headers.append(("Content-Type", f"{media}; charset=utf-8"))
        start_response(status, headers)
        return [body.encode()]

    return app


def main():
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
    args = parser.parse_args()
    if args.command == "stage":
        row = stage_version(args.db, args.store or args.db.parent / "artifacts",
                            args.dense, args.sparse, revision=args.revision,
                          dense_sha=args.dense_sha, sparse_sha=args.sparse_sha)
        print(json.dumps(row, ensure_ascii=False))
    else:
        with make_server("127.0.0.1", args.port, application(args.db)) as server:
            server.serve_forever()


if __name__ == "__main__":
    main()
