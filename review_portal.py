"""Loopback form for independently grading a frozen, blinded DEV packet."""

import argparse
from hashlib import sha256
from html import escape
import json
from pathlib import Path
from urllib.parse import parse_qs
from wsgiref.simple_server import make_server


from generation_review import SCHEMA, generation_votes, render_generation_cases, validate_generation_cases


def load_packet(path, expected_sha):
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != expected_sha:
        raise ValueError("review packet SHA-256 mismatch")
    packet = json.loads(raw)
    if (packet.get("split") != "diagnostic_dev"
            and (packet.get("schema"), packet.get("split")) != (SCHEMA, "diagnostic-dev")):
        raise ValueError("only diagnostic DEV packets are accepted")
    return packet


def validate_review(packet, document, packet_sha):
    if not isinstance(document, dict) or set(document) != {"reviewer_reference", "packet_sha256", "cases"}:
        raise ValueError("review fields are invalid")
    reviewer = document["reviewer_reference"]
    if not isinstance(reviewer, str) or not reviewer.strip() or len(reviewer) > 200:
        raise ValueError("independent reviewer reference is required")
    if document["packet_sha256"] != packet_sha:
        raise ValueError("review targets a different packet")
    case_ids = {row["id"] for row in packet["cases"]}
    if not isinstance(document["cases"], dict) or set(document["cases"]) != case_ids:
        raise ValueError("review must cover every case")
    if packet.get("schema") == SCHEMA:
        validate_generation_cases(packet, document["cases"])
        return document
    for case in packet["cases"]:
        vote = document["cases"][case["id"]]
        if not isinstance(vote, dict) or set(vote) != {"status", "grades", "note"}:
            raise ValueError(f"{case['id']}: invalid vote")
        grades, status, note = vote["grades"], vote["status"], vote["note"]
        if (not isinstance(grades, dict)
                or set(grades) != {item["handle"] for item in case["candidates"]}
                or any(type(grade) is not int or grade not in (0, 1) for grade in grades.values())):
            raise ValueError(f"{case['id']}: mark every candidate")
        if not isinstance(note, str) or len(note) > 2000:
            raise ValueError(f"{case['id']}: invalid note")
        if status == "unresolved" and note.strip():
            continue
        if status == "answerable" and any(grades.values()):
            continue
        if status == "no_evidence" and not any(grades.values()) and note.strip():
            continue
        raise ValueError(f"{case['id']}: inconsistent status or missing explanation")
    return document


def render_retrieval_cases(packet):
    sections = []
    for case in packet["cases"]:
        key = escape(case["id"])
        status = (f'<label>وضعیت <select required name="{key}:status"><option value="">انتخاب</option>'
                  '<option value="answerable">دارای شاهد</option><option value="no_evidence">بی‌شاهد</option>'
                  '<option value="unresolved">نیاز به بررسی</option></select></label>')
        candidates = "".join(
            f'<fieldset><legend><bdi>{escape(row["source"])}:{row["line"]}</bdi></legend>'
            f'<p dir="auto">{escape(row["quote"])}</p><label>شاهد <select required '
            f'name="{key}:{escape(row["handle"])}"><option value="">انتخاب</option>'
            '<option value="1">مرتبط</option><option value="0">ناکافی</option></select></label></fieldset>'
            for row in case["candidates"]
        )
        sections.append(f'<section><h2>{key} · {escape(case["question"])}</h2>{status}'
                        f'<label>دلیل یا شاهد خارج از بسته <textarea name="{key}:note" '
                        f'maxlength="2000"></textarea></label>{candidates}</section>')
    return "".join(sections)


def render_form(packet):
    generation = packet.get("schema") == SCHEMA
    sections = render_generation_cases(packet) if generation else render_retrieval_cases(packet)
    kind = "پاسخ مولد" if generation else "بازیابی"
    return ('<!doctype html><html lang="fa" dir="rtl"><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            '<title>داوری مستقل DEV</title><style>body{font:1rem system-ui;max-width:65rem;margin:2rem auto;'
            'padding:0 1rem;color:#17233a;background:#f7f9fd}fieldset,section{margin:1rem 0;padding:1rem}'
            'fieldset{background:white;border:1px solid #dfe5ef}label{display:block;margin:.5rem 0}'
            'button,select,input,textarea{font:inherit}textarea{display:block;width:95%;min-height:3rem}</style><main>'
            f'<h1>داوری مستقل {kind} DEV</h1>'
            '<p>برای بی‌شاهد یا نیاز به بررسی، دلیل را ثبت کنید. فرم پس از ثبت یک JSON برای دانلود می‌دهد.</p>'
            '<form method="post"><label>مرجع داور <input name="reviewer" required maxlength="200"></label>'
            + sections + '<button>دریافت فایل داوری</button></form></main></html>')


def _votes(packet, packet_sha, data):
    return {"reviewer_reference": data["reviewer"], "packet_sha256": packet_sha, "cases": {
        case["id"]: {"status": data[f'{case["id"]}:status'], "note": data.get(f'{case["id"]}:note', ""),
                     "grades": {row["handle"]: int(data[f'{case["id"]}:{row["handle"]}'])
                                for row in case["candidates"]}}
        for case in packet["cases"]
    }}


def application(packet, packet_sha):
    def app(env, start_response):
        method = env["REQUEST_METHOD"]
        headers = [("Cache-Control", "no-store")]
        media = "text/html"
        if env.get("HTTP_HOST", "").split(":")[0] not in ("127.0.0.1", "localhost"):
            status, body = "403 Forbidden", "Loopback only"
        elif env["PATH_INFO"] != "/":
            status, body = "404 Not Found", "Not found"
        elif method == "GET":
            status, body = "200 OK", render_form(packet)
        elif method == "POST":
            try:
                size = int(env.get("CONTENT_LENGTH") or "0")
                if not 0 < size <= 450_000:
                    raise ValueError("invalid review size")
                fields = parse_qs(env["wsgi.input"].read(size).decode(), keep_blank_values=True,
                                  max_num_fields=1000)
                if any(len(values) != 1 for values in fields.values()):
                    raise ValueError("duplicate form values")
                data = {field: values[0] for field, values in fields.items()}
                votes = generation_votes if packet.get("schema") == SCHEMA else _votes
                document = validate_review(packet, votes(packet, packet_sha, data), packet_sha)
            except (KeyError, ValueError):
                status, body = "400 Bad Request", "داوری ناقص یا ناسازگار است."
            else:
                status, media = "200 OK", "application/json"
                filename = "generation-dev-review.json" if packet.get("schema") == SCHEMA else "dev-review.json"
                headers.append(("Content-Disposition", f'attachment; filename="{filename}"'))
                body = json.dumps(document, ensure_ascii=False, indent=2)
        else:
            status, body = "405 Method Not Allowed", "Method not allowed"
        headers.append(("Content-Type", f"{media}; charset=utf-8"))
        start_response(status, headers)
        return [body.encode()]

    return app


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--packet", type=Path, required=True)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--port", type=int, default=8766)
    parser.add_argument("--validate", type=Path, help="validate a previously downloaded review and exit")
    args = parser.parse_args()
    packet = load_packet(args.packet, args.sha256)
    if args.validate:
        validate_review(packet, json.loads(args.validate.read_bytes()), args.sha256)
        print(json.dumps({"valid": True, "packet_sha256": args.sha256, "cases": len(packet["cases"])}))
    else:
        with make_server("127.0.0.1", args.port, application(packet, args.sha256)) as server:
            print(f"http://127.0.0.1:{server.server_port}/", flush=True)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass
