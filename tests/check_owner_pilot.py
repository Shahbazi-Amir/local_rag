"""Exercise the owner entry point via HTTP against the reviewed public cache."""

import argparse
from base64 import b64encode
import json
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from arvan_pilot import LEDGER
from pilot_budget import checkpoint_totals


def invoke(*args):
    return subprocess.check_output([sys.executable, "-B", str(ROOT / "owner_pilot.py"), *map(str, args)],
                                   cwd=ROOT, text=True)


def exchange(base, route, fields=None, *, form=False):
    raw = None
    if fields is not None:
        raw = (urlencode(fields) if form else json.dumps(fields)).encode()
    req = Request(base + route, data=raw)
    if raw is not None:
        req.add_header("Content-Type", "application/x-www-form-urlencoded" if form else "application/json")
    try:
        with urlopen(req, timeout=40) as res:
            return res.status, res.read().decode()
    except HTTPError as exc:
        return exc.code, exc.read().decode()


def make_pdf():
    import fitz

    with fitz.open() as pdf:
        pdf.new_page().insert_text((40, 50), "nativepilotmarker")
        page = pdf.new_page(width=80, height=80)
        with fitz.open() as image:
            page_image = image.new_page(width=80, height=80)
            page_image.insert_text((8, 24), "991117")
            pixmap = page_image.get_pixmap()
        page.insert_image(page.rect, pixmap=pixmap)
        return pdf.tobytes()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--e5", type=Path, required=True)
    parser.add_argument("--focused", action="store_true", help="exercise the 077 cached response policy")
    args = parser.parse_args()
    before = checkpoint_totals(LEDGER)
    with TemporaryDirectory() as work:
        workspace = Path(work) / "pilot"
        dest = Path(work) / "recovered"
        policy, pin = (("chat-policy-focused-v3.json", "2ac90dcdd4c564c9fabf32f16c8cfd7078615393d7ca1341d7a3db4b626b3a43")
                       if args.focused else ("chat-policy.json", "af97113eeeb0fe6fcea5627d2cbd269b3160323bcf582731b73418c732f032fe"))
        source = ROOT / ".m00-runtime/arvan-public-073" / policy
        seed = json.loads(invoke("prepare", "--workspace", workspace, "--policy", source, "--policy-sha", pin))
        with (Path(work) / "startup.log").open("w+") as log:
            proc = subprocess.Popen([sys.executable, "-B", str(ROOT / "owner_pilot.py"), "start", "--workspace",
                                     str(workspace), "--e5", str(args.e5.resolve()), "--port", "0"],
                                    cwd=ROOT, stdout=log, stderr=log)
            try:
                deadline = monotonic() + 85
                until = re.compile(r"http://127\.0\.0\.1:(\d+)/versions")
                while monotonic() < deadline:
                    log.seek(0)
                    hit = until.search(log.read())
                    if hit:
                        break
                    if proc.poll() is not None:
                        log.seek(0)
                        raise RuntimeError(log.read())
                    sleep(0.25)
                else:
                    raise RuntimeError("pilot startup timed out")
                base = f"http://127.0.0.1:{hit[1]}"
                assert json.loads(exchange(base, "/api/v1/readiness")[1])["generation_profile"] == "arvan-gemini"
                _, form = exchange(base, "/import")
                ingest_token = re.search(r'token:"([^"]+)"', form)[1]
                payload = {"name": "mixed.pdf", "base64": b64encode(make_pdf()).decode()}
                status, body = exchange(base, "/api/v1/ingest", {"corpus": "execution", "files": [payload],
                                                                   "token": ingest_token})
                assert status == 202
                job = json.loads(body)
                until_stage = monotonic() + 30
                while job["phase"] in ("queued", "indexing", "staging") and monotonic() < until_stage:
                    sleep(0.2)
                    job = json.loads(exchange(base, "/api/v1/ingest?id=" + job["id"])[1])
                assert job["phase"] == "staged", job
                [quarantine] = job["result"]["quarantine"]
                assert quarantine["reason"] == "ocr_review_required" and quarantine["pages"] == [2]
                draft = job["result"]["draft"]
                assert draft["members"] == 1
                _, versions = exchange(base, "/versions")
                token = re.search(r'name="token" value="([^"]+)"', versions)[1]
                fields = {"id": draft["id"], "expected": seed["id"], "token": token, "operation": "confirm"}
                assert exchange(base, "/versions", fields, form=True)[0] == 200
                assert exchange(base, "/versions", fields, form=True)[0] == 409
                query = lambda q: "/api/v1/search?" + urlencode({"corpus": "execution", "q": q})
                assert json.loads(exchange(base, query("nativepilotmarker"))[1])["hits"]
                assert not json.loads(exchange(base, query("991117"))[1])["hits"]
                _, chat = exchange(base, "/chat?corpus=execution")
                chat_token = re.search(r'name="token" value="([^"]+)"', chat)[1]
                prompt = "نسخهٔ Tesseract.js در OCR فارسی و p50/p95 تکمیل درخواست‌های Qwen استخراجی چقدر بود؟"
                chat_fields = {"corpus": "execution", "q": prompt, "token": chat_token}
                assert exchange(base, "/chat", chat_fields, form=True)[0] == 503
                assert exchange(base, "/versions", {**fields, "id": seed["id"], "expected": draft["id"],
                                                       "operation": "rollback"}, form=True)[0] == 200
                status, chat = exchange(base, "/chat", chat_fields, form=True)
                assert status == 200 and "<blockquote" in chat and "۹٫۹۳۸" in chat
                if args.focused:
                    assert chat.count("<blockquote") == 2
            finally:
                if proc.poll() is None:
                    proc.terminate()
                proc.wait(timeout=45)
        assert proc.returncode == 0
        try:
            exchange(base, "/api/v1/readiness")
        except OSError:
            pass
        else:
            raise AssertionError("pilot port remains open")
        invoke("restore-copy", "--workspace", workspace, "--destination", dest)
        from knowledge_versions import active_versions
        assert active_versions(dest / "registry.sqlite3") == [{"corpus_id": "execution", "active_id": seed["id"]}]
        assert checkpoint_totals(LEDGER) == before
        print(json.dumps({"exit": 0, "loopback": base, "ocr_quarantined_pages": quarantine["pages"],
                          "native_member_count": 1, "activation_and_rollback": True, "stale_switch_denied": True,
                          "unapproved_chat_denied": True, "gemini_cached_citation_rendered": True,
                          "restore_copy": True, "signal_exit": proc.returncode, "port_closed": True,
                          "new_dispatches": 0}, indent=2))


if __name__ == "__main__":
    main()
