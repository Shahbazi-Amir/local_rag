"""Loopback Document Factory pages and bounded HTTP routes."""

from dataclasses import asdict
from html import escape
import json
from secrets import compare_digest, token_urlsafe
import sqlite3
from tempfile import TemporaryFile
from urllib.parse import parse_qs, quote, urlencode
from wsgiref.simple_server import WSGIServer

from factory_jobs import LIMITS, ROOT, corpus_id
from light_runtime import ResourceStop

MENU = (("/", "پیشخوان"), ("/factory/corpora", "پیکره‌ها"), ("/factory/upload", "ورود و تبدیل"),
        ("/factory/review", "بازبینی"), ("/versions", "نسخه‌ها"),
        ("/factory/evidence", "جست‌وجوی شواهد"), ("/chat", "چت"))


class FactoryServer(WSGIServer):
    def get_request(self):
        connection, address = super().get_request()
        connection.settimeout(LIMITS.seconds)
        return connection, address


def shell(path, token, body="<div id=app></div>"):
    chat = '<a class="brand" href="/"><span class="brand-icon" aria-hidden="true">▤</span><span>کارخانهٔ اسناد<small>Local RAG</small></span></a>'
    nav = "".join(f'<a href="{uri}"{(" aria-current=page" if uri == path else "")}>{title}</a>'
                  for uri, title in MENU)
    return (f'<!doctype html><html lang="fa" dir="rtl"><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<meta name="factory-token" content="{escape(token)}"><title>کارخانهٔ اسناد | Local RAG</title>'
            '<link rel="stylesheet" href="/factory/assets/factory.css">'
            '<script defer src="/factory/assets/factory.js"></script>'
            '<a class="skip" href="#content">رفتن به محتوا</a>'
            f'<aside>{chat}<nav aria-label="ناوبری اصلی">{nav}</nav><span class="local-label">● پایلوت محلی</span></aside>'
            f'<main id="content">{body}</main></html>')


def factory_application(service, older, generator):
    token = token_urlsafe(24)
    base_headers = [("Cache-Control", "no-store"), ("X-Content-Type-Options", "nosniff"),
                    ("Content-Security-Policy", "default-src 'none'; script-src 'self'; style-src 'self'; "
                     "connect-src 'self'; img-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'")]

    def reply(start, value, status="200 OK", media="application/json", headers=()):
        payload = json.dumps(value, ensure_ascii=False).encode() if media == "application/json" else value.encode()
        start(status, [*base_headers, ("Content-Type", media + "; charset=utf-8"), *headers])
        return [payload]

    def download(start, stream, filename, media):
        start("200 OK", [*base_headers, ("Content-Type", media),
                         ("Content-Disposition", "attachment; filename*=UTF-8''" + quote(filename, safe=""))])

        def content():
            with stream:
                while block := stream.read(65536):
                    yield block
        return content()

    def old_page(env, start, path):
        status_headers = []
        result = older(env, lambda status, headers: status_headers.extend([status, headers]))
        raw = b"".join(result)
        status, headers = status_headers
        if b"<main>" in raw and any("text/html" in value for name, value in headers if name == "Content-Type"):
            body = raw.decode().split("<main>", 1)[1].split("</main>", 1)[0]
            if path == "/chat":
                body = ('<section class="panel"><a class="button quiet" href="/factory/evidence">جست‌وجوی شواهد بدون ارسال خارجی</a>'
                        '<p class="muted">جست‌وجوی محلی فقط متن شاهد را نشان می‌دهد و جایگزین پاسخ مولد نیست.</p></section>' + body)
            elif path == "/versions":
                body = body.replace("<table>", '<div class="scroll"><table>', 1).replace("</table>", "</table></div>", 1)
            return reply(start, shell(path, token, body), status, "text/html",
                         headers=[("Referrer-Policy", "same-origin")])
        start(status, headers)
        return [raw]

    def witness_route(env,start,path):
        is_image=path.endswith("/witness-page")
        if env["REQUEST_METHOD"]!="GET":
            return reply(start,{"error":"method"},"405 Method Not Allowed")
        try:
            q=parse_qs(env.get("QUERY_STRING",""),max_num_fields=3,strict_parsing=True)
            if set(q)!={"corpus","version","chunk"} or any(len(v)!=1 for v in q.values()):
                raise ValueError("invalid_witness_query")
            args=(q["corpus"][0],q["version"][0],q["chunk"][0])
            if is_image:
                png=service.witness_pdf_preview(*args)
                start("200 OK",[*base_headers,("Content-Type","image/png"),("Content-Length",str(len(png)))])
                return [png]
            d=service.witness_detail(*args)
            corpus=escape(q["corpus"][0],quote=True)
            img_url=escape("/factory/api/witness-page?"+urlencode({k:v[0] for k,v in q.items()}),quote=True)
            original=(f'<section class="panel"><h2>تصویر اصل صفحه {d["page"]}</h2>'
                      f'<div class="pdf-original"><img alt="تصویر اصل صفحه" src="{img_url}"></div>'
                      '<p class="muted">تصویر، فایل اصلی است؛ متن بازخوانی‌شده ممکن است تفاوت داشته باشد.</p></section>') if d["page"] else ""
            basis={"original":"بازهٔ ثبت‌شده در اصل استخراج‌شده","reviewed_markdown":"بازهٔ Markdown بازبینی‌شده",
                   "derived_block":"بازهٔ درون بلوک مشتق‌شده؛ نه offset اصل"}[d["offset_basis"]]
            bbox="" if not d["bbox"] else "<p>مختصات اصل PDF: "+escape(", ".join(str(round(x,1)) for x in d["bbox"]))+"</p>"
            body=(f'<section class="panel"><h1>منشأ شاهد در نسخهٔ فعال</h1>'
                  '<p class="notice">صحت منشأ فنی کنترل شده است؛ این صفحه درستی پاسخ علمی را تضمین نمی‌کند.</p>'
                  f'<p><bdi>{escape(d["source"])}</bdi> · بازبینی {d["revision"]}</p>'
                  f'<p>آخرین بازبینی سند: {d["current_revision"]}؛ متن زیر متعلق به بازبینی پین‌شده در نسخهٔ فعال است.</p>'
                  f'<p><bdi>{escape(d["part"])}</bdi> · {d["start"]}–{d["end"]} · {basis}</p>{bbox}'
                  f'<p>نسخه: <code>{escape(d["version"])}</code></p><p>SHA-256 اصل: <code>{escape(d["source_sha256"])}</code></p>'
                  '<h2>بلوک کامل همان بازبینی</h2>'
                  f'<pre class="witness-block" dir="auto">{escape(d["before"])}<mark>{escape(d["quote"])}</mark>{escape(d["after"])}</pre>'
                  f'<a href="/chat?corpus={corpus}">بازگشت به چت</a> · <a href="/factory/evidence?corpus={corpus}">جست‌وجوی شواهد</a></section>{original}')
            return reply(start,shell(path,token,body),media="text/html")
        except (LookupError,FileNotFoundError):
            status,message="404 Not Found","این شاهد یا نسخه فعال و منشأ پین‌شدهٔ آن در دسترس نیست."
        except (ValueError,TypeError):
            status,message="400 Bad Request","کنترل هویت یا منشأ شاهد موفق نبود."
        except (OSError,sqlite3.Error,ResourceStop):
            status,message="503 Service Unavailable","خواندن منشأ یا تصویر اصل ممکن نشد."
        if is_image:
            return reply(start,{"error":"witness_unavailable"},status)
        return reply(start,shell(path,token,'<section class="panel"><h1>منشأ در دسترس نیست</h1><p>'+message+"</p></section>"),status,"text/html")

    def app(env, start):
        path, method = env["PATH_INFO"], env["REQUEST_METHOD"]
        host = env.get("HTTP_HOST", "").split(":")[0]
        if host not in ("127.0.0.1", "localhost"):
            return reply(start, {"error": "local_only"}, "403 Forbidden")
        if path in ("/factory/witness","/factory/api/witness-page"):
            return witness_route(env,start,path)
        if path == "/chat" and method == "GET" and generator is None:
            corpus = parse_qs(env.get("QUERY_STRING", "")).get("corpus", [""])[0]
            link = "/factory/evidence" + ("?corpus=" + quote(corpus, safe="") if corpus else "")
            body = ('<section class="panel"><h1>چت محلی</h1><p>مدل پاسخ پیکربندی نشده است. برای جست‌وجوی متن شواهد، به مدل مولد یا اتصال خارجی نیاز نیست.</p>'
                    f'<a class="button" href="{escape(link, quote=True)}">جست‌وجوی شواهد</a></section>')
            return reply(start, shell(path, token, body), media="text/html")
        if path in ("/chat", "/versions"):
            return old_page(env, start, path)
        if path == "/import":
            return reply(start, {}, "303 See Other", headers=[("Location", "/factory/upload")])
        if path in {uri for uri, _ in MENU} | {"/factory/build"}:
            if method == "GET":
                return reply(start, shell(path, token), media="text/html")
            return reply(start, {"error": "method"}, "405 Method Not Allowed")
        if method == "GET" and path in ("/factory/assets/factory.css", "/factory/assets/factory.js"):
            asset = ROOT / "factory_assets" / path.rsplit("/", 1)[-1]
            return reply(start, asset.read_text(), media="text/css" if asset.suffix == ".css" else "text/javascript")
        if not path.startswith("/factory/api/"):
            return older(env, start)
        parts = path.removeprefix("/factory/api/").split("/")
        try:
            if method == "POST":
                if not compare_digest(env.get("HTTP_X_FACTORY", "").encode(), token.encode()):
                    return reply(start, {"error": "invalid_token"}, "403 Forbidden")
                length = int(env.get("CONTENT_LENGTH") or "0")
                if len(parts) == 3 and parts[0] == "jobs" and parts[2] == "files":
                    name = parse_qs(env.get("QUERY_STRING", ""), max_num_fields=4)["name"][0]
                    return reply(start, service.upload(parts[1], name, length, env["wsgi.input"]), "201 Created")
                if not 0 < length <= 2 * 1024**2 + 4096:
                    raise ValueError("request_size_limit")
                raw = env["wsgi.input"].read(length)
                if len(raw) != length:
                    raise ValueError("incomplete_upload")
                data = json.loads(raw)
                if not isinstance(data, dict):
                    raise ValueError("invalid_request")
                if parts == ["corpora"]:
                    service.create_corpus(data["id"], data["label"])
                    return reply(start, {}, "201 Created")
                if parts == ["jobs"]:
                    return reply(start, service.new_upload(data["corpus"]), "201 Created")
                if parts == ["evidence"]:
                    mode = data.get("mode", "sparse")
                    try:
                        version, hits = service.search_evidence(data["corpus"], data["question"],
                                                               mode, data.get("top_k", 5))
                    except LookupError:
                        return reply(start, {"error": "active_corpus_unavailable"}, "404 Not Found")
                    except ResourceStop:
                        return reply(start, {"error": "resource_limit"}, "503 Service Unavailable")
                    except RuntimeError:
                        return reply(start, {"error": "retrieval_failed"}, "503 Service Unavailable")
                    return reply(start, {"version_id": version, "mode": "local_" + mode + "_retrieval",
                                         "encoder_revision": service.e5.name if mode != "sparse" else None,
                                         "reranker_revision": service.reranker.name if mode == "reranked" else None,
                                         "hits": [{"evidence": asdict(chunk), "score": score} for chunk, score in hits]})
                if parts == ["build"]:
                    return reply(start, service.build(data["corpus"], data["mode"], data["selection"], data["expected"]),
                                 "202 Accepted")
                if len(parts) == 3 and parts[0] == "jobs":
                    ident, action = parts[1:]
                    if action == "start":
                        return reply(start, service.start_conversion(ident), "202 Accepted")
                    if action == "retry":
                        result = service.retry_index(ident) if service.get(ident)["kind"] == "index" else service.start_conversion(ident)
                        return reply(start, result, "202 Accepted")
                    if action == "cancel":
                        service.cancel(ident)
                        return reply(start, {}, "202 Accepted")
                if len(parts) == 3 and parts[0] == "docs" and parts[2] == "review":
                    return reply(start, service.review(parts[1], data["revision"], edited=data.get("edited"),
                                                       reviewer=data.get("reviewer", ""), note=data.get("note", ""),
                                                       approve=data.get("approve") is True,
                                                       layout=data.get("layout", False),
                                                       block_patch=data.get("block_patch"),
                                                       confirm_numbers=data.get("confirm_numbers", False),
                                                       scan_pages=data.get("scan_pages"), repair_pages=data.get("repair_pages")))
            elif method == "GET":
                if parts == ["state"]:
                    from arvan_chat import ArvanChat
                    return reply(start, {"corpora": service.corpora(), "jobs": service.recent(),
                                         "documents": service.documents(), "gemini": isinstance(generator, ArvanChat),
                                         "generation_configured": generator is not None,
                                         "index_configured": bool(service.e5), "model_loaded": service.embedder is not None,
                                         "reranker_configured": bool(service.reranker),
                                         "storage": service.storage_status(),
                                         "limits": {"file": LIMITS.archive_bytes, "batch": LIMITS.total_bytes,
                                                    "count": LIMITS.entries, "private": service.private_limit,
                                                    "text": 2 * 1024**2}})
                if len(parts) >= 2 and parts[0] == "jobs":
                    if len(parts) == 2:
                        return reply(start, service.get(parts[1]))
                    if parts[2:] == ["bundle"]:
                        output = TemporaryFile(dir=service.root)
                        try:
                            service.bundle(parts[1], output)
                            output.seek(0)
                            return download(start, output, "derivatives.zip", "application/zip")
                        except BaseException:
                            output.close()
                            raise
                if len(parts) >= 2 and parts[0] == "docs":
                    if parts[2:]==["pdf-page"]:
                        query=parse_qs(env.get("QUERY_STRING",""),max_num_fields=1)
                        values=query.get("number",[])
                        if len(values)!=1 or not values[0].isascii() or not values[0].isdigit() or len(values[0])>5:
                            raise ValueError("pdf_preview_page_unavailable")
                        try:
                            png=service.pdf_page_preview(parts[1],int(values[0]))
                        except ResourceStop:
                            return reply(start,{"error":"resource_limit"},"503 Service Unavailable")
                        start("200 OK",[*base_headers,("Content-Type","image/png"),("Content-Length",str(len(png)))])
                        return [png]
                    doc, sidecar, md = service.get_document(parts[1])
                    if len(parts) == 2:
                        return reply(start, {"document": doc, "sidecar": sidecar, "markdown": md.read_bytes().decode()})
                    if parts[2:] == ["markdown"]:
                        name = doc["source"]["name"].rsplit("/", 1)[-1].rsplit(".", 1)[0] + ".md"
                        return download(start, md.open("rb"), name, "text/markdown")
                    if parts[2:] == ["original"]:
                        return download(start, (service.root / doc["stored"]).open("rb"),
                                        doc["source"]["name"].rsplit("/", 1)[-1], "application/octet-stream")
                    if parts[2:] == ["sidecar"]:
                        return reply(start, sidecar, headers=[("Content-Disposition", 'attachment; filename="provenance.json"')])
            else:
                return reply(start, {"error": "method"}, "405 Method Not Allowed")
        except FileNotFoundError:
            return reply(start, {"error": "not_found"}, "404 Not Found")
        except FileExistsError:
            return reply(start, {"error": "already_exists"}, "409 Conflict")
        except (ValueError, KeyError, TypeError) as exc:
            label = str(exc)
            if not label.isascii() or not label.replace("_", "").isalnum():
                label = "invalid_request"
            return reply(start, {"error": label}, "400 Bad Request")
        except TimeoutError:
            return reply(start, {"error": "upload_timeout"}, "408 Request Timeout")
        except (OSError, sqlite3.Error):
            return reply(start, {"error": "storage_unavailable"}, "503 Service Unavailable")
        return reply(start, {"error": "not_found"}, "404 Not Found")

    return app
