"""Single-user loopback chat views and POST handler."""

from html import escape
import json
from secrets import compare_digest, token_urlsafe
import sqlite3
from urllib.parse import parse_qs, urlencode

from generation import GenerationError
from knowledge_chat import chat_history, chat_turn, local_candidate_limit
from light_runtime import ResourceStop


def _render(corpus, turns, token, message, external, candidate_limit=5, witness_links=False):
    sections = []

    def witness_link(turn,c):
        if not witness_links:
            return ""
        query=urlencode({"corpus":corpus,"version":turn["version_id"],"chunk":c["id"]})
        return f'<a href="/factory/witness?{escape(query,quote=True)}">بررسی منشأ همین شاهد</a>'
    for turn in turns:
        blocks = []
        for claim in turn["result"]["claims"]:
            references = "".join(
                f'<li><bdi>{escape(c["source"])}</bdi> · '
                f'{escape(c["part"] or str(c["line"]))} · {c["start"]}–{c["end"]}'
                f'<details><summary>متن شاهد</summary><blockquote dir="auto">'
                f'{escape(c.get("quote", ""))}</blockquote></details>{witness_link(turn,c)}</li>'
                for c in claim["citations"]
            )
            blocks.append(f'<p dir="auto">{escape(claim["text"])}</p><ul>{references}</ul>')
        locally_search = ""
        if witness_links:
            # Keep the question out of the server request URL and logs. A
            # deliberate click only prefills the local evidence form.
            url = "/factory/evidence?" + urlencode({"corpus": corpus}) + "#" + urlencode({"q": turn["question"]})
            locally_search = f'<p><a href="{escape(url, quote=True)}">جست‌وجوی دوبارهٔ شواهد همین پرسش</a></p>'
        sections.append(f'<article><h2 dir="auto">{escape(turn["question"])}</h2>'
                        + ('<p>نمایه آزمایشی بازیابی: ۹ نامزد واژگانی</p>' if turn.get("retrieval_profile", {}).get("policy") == "expanded-context.dev1" else "")
                        + ("".join(blocks) or "<p>شاهد کافی در شواهد بررسی‌شده پیدا نشد.</p>")
                        + ('<p class="notice">این نقل‌قول انتخاب‌شده از پیکره است؛ صحت ارتباط آن با پرسش نیازمند بررسی است.</p>' if witness_links and blocks and turn["result"]["mode"]=="extractive" else "") + locally_search + "</article>")
    return ('<!doctype html><html lang="fa" dir="rtl"><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            '<title>چت دانش محلی</title><style>body{font:1rem system-ui;max-width:48rem;'
            'margin:2rem auto;padding:0 1rem;color:#17233a;background:#f7f9fd}'
            'article,form{padding:1rem;background:white;margin:1rem 0;border-radius:.6rem}'
            'label{display:block;margin:.5rem 0}textarea{width:95%;min-height:4rem}'
            'button{padding:.5rem 1rem}</style><main><h1>چت دانش محلی</h1><p><a href="/">رجیستر دانش</a></p>'
            + (f'<p role="status">{escape(message)}</p>' if message else "") + "".join(sections)
            + ('<p>حالت آزمایشی محلی: ۹ نامزد واژگانی؛ کیفیت پاسخ تأیید نشده است. ظرفیت Context و قواعد منشأ همچنان اعمال می‌شوند.</p>' if candidate_limit == 9 else "")
            + ('<p>پرسش و شواهد مجاز برای پاسخ به درگاه آروان ارسال می‌شوند. فقط پرسش عمومی وارد کنید.</p>'
               if external else "") + '<form action="/chat" method="post">'
            f'<input type="hidden" name="token" value="{token}">'
            f'<label>پیکره <input name="corpus" value="{escape(corpus)}" required></label>'
            '<label>پرسش <textarea name="q" maxlength="1024" required dir="auto"></textarea></label>'
            '<button>ارسال</button></form></main></html>')


def chat_handler(db_path, generate, *, witness_links=False):
    from arvan_chat import ArvanChat

    token = token_urlsafe(24)
    external = isinstance(generate, ArvanChat)

    def handle(environ):
        method, path = environ["REQUEST_METHOD"], environ["PATH_INFO"]
        is_api = path == "/api/v1/chat"
        content_type = "application/json" if is_api else "text/html"

        def reply(status, corpus="", turns=(), error=None):
            body = json.dumps({"turns": turns, "error": error}, ensure_ascii=False) if is_api else (
                _render(corpus, turns, token, error, external, local_candidate_limit(generate), witness_links)
            )
            return status, content_type, body

        if generate is None:
            return reply("503 Service Unavailable", error="مدل محلی آماده نیست.")
        host = environ.get("HTTP_HOST", "").split(":")[0]
        if host not in ("127.0.0.1", "localhost"):
            return reply("403 Forbidden", error="فقط دسترسی محلی مجاز است.")
        if method not in ("POST", "GET"):
            return reply("405 Method Not Allowed", error="روش درخواست پشتیبانی نمی‌شود.")
        try:
            if method == "POST":
                length = int(environ.get("CONTENT_LENGTH") or "0")
                if not 0 < length <= 8192:
                    raise ValueError("invalid length")
                raw = environ["wsgi.input"].read(length).decode()
                if is_api:
                    data = json.loads(raw)
                else:
                    data = {key: values[0] for key, values in parse_qs(raw).items()}
                if not isinstance(data, dict):
                    raise ValueError("invalid input")
                key = data.get("token", "")
                if not isinstance(key, str) or not compare_digest(key.encode(), token.encode()):
                    return reply("403 Forbidden", error="درخواست محلی معتبر نیست.")
                corpus, question = data.get("corpus"), data.get("q")
                if not isinstance(corpus, str) or not isinstance(question, str) or (
                    not corpus.strip() or len(corpus) > 160 or not question.strip() or len(question) > 1024
                ):
                    raise ValueError("invalid question")
                turn = chat_turn(db_path, corpus, question, generate)
                if is_api:
                    return reply("200 OK", corpus, [turn])
            else:
                corpus = parse_qs(environ.get("QUERY_STRING", "")).get("corpus", [""])[0]
            return reply("200 OK", corpus, chat_history(db_path, corpus) if corpus else [])
        except LookupError:
            return reply("404 Not Found", error="نسخهٔ فعالی برای پیکره پیدا نشد.")
        except (ValueError, KeyError):
            return reply("400 Bad Request", error="درخواست قابل پردازش نیست.")
        except ResourceStop:
            return reply("503 Service Unavailable", error="پردازش محلی به دلیل محدودیت منابع متوقف شد.")
        except (OSError, sqlite3.Error, GenerationError):
            return reply("503 Service Unavailable", error="آماده‌سازی پاسخ ممکن نشد.")

    return handle
