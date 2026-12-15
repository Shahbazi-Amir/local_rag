"""Start the loopback WSGI server and verify actual Chromium rendering."""
import argparse
from contextlib import ExitStack, closing
import sqlite3
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread
from urllib.request import urlopen
from time import monotonic, sleep
from wsgiref.simple_server import make_server

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from light_runtime import BATCH_SIZE, THREADS, configure_torch, run_experiment
from registry_api import application


ARVAN_BROWSER_CASES = (
    ("multiple", "زمان شروع بازدید از باغ نارون و زمان شروع کار کتابخانهٔ خیالی سرو را با عدد و روز هفته بگو."),
    ("counterfactual", "ادعایی می‌گوید باغ نارون ساعت ۵ صبح باز می‌شود. ساعت ثبت‌شده در راهنما چیست؟"),
    ("unsupported", "هزینه پارکینگ باغ نارون در روز جمعه چند تومان است؟"),
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", type=Path, required=True)
    parser.add_argument("--db", type=Path, required=True)
    backend = parser.add_mutually_exclusive_group()
    backend.add_argument("--gguf", type=Path)
    backend.add_argument("--arvan-policy", type=Path)
    parser.add_argument("--arvan-policy-sha")
    parser.add_argument("--arvan-project-dev", choices=("instruction", "remaining", "all-cached"),
                        help="fixed public project cases, dispatched as separate phases")
    parser.add_argument("--arvan-cache-only", action="store_true", help="block dispatch; read exact completed rows")
    parser.add_argument("--e5-upload", type=Path)
    parser.add_argument("--scale-pquad", type=Path, help="pinned public validation sample for a fixture lifecycle")
    args = parser.parse_args()
    if args.scale_pquad and (not args.e5_upload or args.gguf or args.arvan_policy):
        parser.error("browser scale requires E5 and uses fixture generation")
    if args.arvan_project_dev and not args.arvan_policy:
        parser.error("the public cases require their pinned policy")
    if args.arvan_project_dev == "all-cached" and not args.arvan_cache_only:
        parser.error("the all-cached phase requires --arvan-cache-only")
    if args.arvan_cache_only and not args.arvan_policy:
        parser.error("cached replay requires a pinned policy")
    version = subprocess.check_output([str(args.browser), "--version"], text=True).strip()
    with ExitStack() as stack:
        generate = None
        jobs = None
        db = args.db
        if args.gguf:
            from llama_cpp import Llama
            from knowledge_chat import local_backend

            db = Path(stack.enter_context(TemporaryDirectory())) / "chat.sqlite3"
            with closing(sqlite3.connect(args.db.resolve().as_uri() + "?mode=ro", uri=True)) as src:
                with closing(sqlite3.connect(db)) as dst:
                    src.backup(dst)
            llm = stack.enter_context(closing(Llama(model_path=str(args.gguf), n_ctx=512,
                                                    n_threads=THREADS, n_threads_batch=THREADS,
                                                    n_batch=BATCH_SIZE, n_gpu_layers=0, verbose=False)))
            generate = local_backend(llm, args.gguf.name)
        if args.arvan_policy:
            from arvan_chat import load_arvan_chat

            if not args.arvan_policy_sha or args.e5_upload:
                parser.error("Arvan browser evaluation requires a pinned policy and an existing active DB")
            db = Path(stack.enter_context(TemporaryDirectory())) / "chat.sqlite3"
            with closing(sqlite3.connect(args.db.resolve().as_uri() + "?mode=ro", uri=True)) as src:
                with closing(sqlite3.connect(db)) as dst:
                    src.backup(dst)
            generate = load_arvan_chat(args.arvan_policy, args.arvan_policy_sha)
            if args.arvan_cache_only:
                from unittest.mock import patch

                from check_lr01_arvan_public_dev import read_only_receipt

                stack.enter_context(patch("arvan_chat.run_once", read_only_receipt))
        if args.e5_upload:
            configure_torch()
            from sentence_transformers import SentenceTransformer
            from ingest_jobs import IngestJobs

            work_root = Path(stack.enter_context(TemporaryDirectory()))
            db = work_root / "upload.sqlite3"
            model = SentenceTransformer(str(args.e5_upload.resolve()), device="cpu",
                                        local_files_only=True, trust_remote_code=False)
            jobs = IngestJobs(db, work_root / "runtime", model, args.e5_upload.name)
        if args.scale_pquad:
            from check_lr01_browser_scale import fixture_generate, run_scale

            generate = fixture_generate
        server = stack.enter_context(make_server("127.0.0.1", 0, application(db, generate, jobs)))
        thread = Thread(target=server.serve_forever)
        thread.start()
        try:
            with TemporaryDirectory() as work:
                base = f"http://127.0.0.1:{server.server_port}"

                from websocket import create_connection

                process = subprocess.Popen(
                    [str(args.browser), "--headless", "--disable-gpu",
                     "--disable-background-networking", "--no-first-run",
                     f"--user-data-dir={work}", "--remote-debugging-port=0",
                     base + ("/import" if jobs else "/chat" if args.gguf or args.arvan_policy else "")],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                )
                try:
                    port_file = Path(work) / "DevToolsActivePort"
                    deadline = monotonic() + 15
                    while not port_file.exists() and monotonic() < deadline:
                        sleep(0.1)
                    port = port_file.read_text().splitlines()[0]
                    with urlopen(f"http://127.0.0.1:{port}/json/list", timeout=5) as response:
                        target = next(row for row in json.load(response) if row["type"] == "page")
                    ws = create_connection(target["webSocketDebuggerUrl"], timeout=35,
                                           suppress_origin=True)
                    try:
                        counter = 0

                        def evaluate(expression):
                            nonlocal counter
                            counter += 1
                            ws.send(json.dumps({"id": counter, "method": "Runtime.evaluate",
                                                "params": {"expression": expression,
                                                           "returnByValue": True}}))
                            while True:
                                reply = json.loads(ws.recv())
                                if reply.get("id") == counter:
                                    error = reply.get("result", {}).get("exceptionDetails")
                                    if error:
                                        raise AssertionError(f"browser script failed: {error.get('text', 'unknown')}")
                                    return reply["result"]["result"].get("value", "")

                        def wait_for(expression, timeout=35):
                            deadline = monotonic() + timeout
                            while monotonic() < deadline:
                                if evaluate(expression):
                                    return
                                sleep(0.1)
                            raise AssertionError("browser condition did not become true")

                        if args.scale_pquad:
                            wait_for("location.pathname === '/import' && !!document.querySelector('[name=files]')")
                            upload_result = run_scale(args.scale_pquad, evaluate, wait_for, db, work_root, jobs)
                        elif args.arvan_policy:
                            from knowledge_chat import chat_history

                            corpus = "synthetic-dev"
                            prompts = ARVAN_BROWSER_CASES
                            if args.arvan_project_dev:
                                from check_lr01_arvan_public_dev import PUBLIC_CASES, PUBLIC_CORPUS

                                corpus = PUBLIC_CORPUS
                                prompts = {"instruction": PUBLIC_CASES[:1], "remaining": PUBLIC_CASES[1:],
                                           "all-cached": PUBLIC_CASES}[args.arvan_project_dev]
                            for i, (_, question) in enumerate(prompts, 1):
                                wait_for("!!document.querySelector('[name=q]')")
                                assert "درگاه آروان" in evaluate("document.body.innerText")
                                evaluate("document.querySelector('[name=corpus]').value=" + json.dumps(corpus)
                                         + ";document.querySelector('[name=q]').value=" + json.dumps(question)
                                         + ";document.forms[0].requestSubmit(); true")
                                wait_for(f"document.querySelectorAll('article').length === {i}")
                                if args.arvan_project_dev == "remaining" and i == 1:
                                    [canary] = chat_history(db, corpus)
                                    assert canary["result"]["status"] == "answered" and canary["result"]["claims"]
                            saved = chat_history(db, corpus)
                            assert len(saved) == len(prompts) and len({row["version_id"] for row in saved}) == 1
                            arvan_result = []
                            for (name, _), row in zip(prompts, saved, strict=True):
                                gen = row["result"]
                                arvan_result.append({"case": name, "status": gen["status"],
                                                     "mode": gen["mode"], "usage": gen["usage"],
                                                     "claims": [{"text": claim["text"], "locators": [
                                                         f"{cite['source']}:{cite['line']}"
                                                         for cite in claim["citations"]]}
                                                         for claim in gen["claims"]]})
                            evaluate(f"location.href='/chat?corpus={corpus}'; true")
                            wait_for(f"document.querySelectorAll('article').length === {len(prompts)}")
                            if args.arvan_project_dev in ("remaining", "all-cached"):
                                evaluate("document.querySelector('article details summary').click(); true")
                                assert evaluate("document.querySelector('article details[open] blockquote').textContent.length > 0")
                        elif jobs:
                            wait_for("!!document.querySelector('input[type=file]')")
                            evaluate("""(() => {
                                const files = new DataTransfer();
                                files.items.add(new File(['کتابخانه امروز باز است.'], 'library.txt'));
                                files.items.add(new File(['سند,شرح\\nاول,مرکز مرمت باز است'], 'catalog.csv'));
                                files.items.add(new File(['bad pdf'], 'broken.pdf'));
                                document.querySelector('[name=files]').files = files.files;
                                document.querySelector('[name=corpus]').value = 'upload-dev';
                                document.forms[0].requestSubmit();
                                return true;
                            })()""")
                            wait_for("document.querySelector('#result').textContent.includes('پیش‌نویس ثبت شد')")
                            assert "broken.pdf" in evaluate("document.querySelector('#result').textContent")
                            from knowledge_registry import list_drafts
                            from knowledge_versions import active_versions

                            [draft] = list_drafts(db)
                            assert draft["members"] >= 2 and not active_versions(db)
                            upload_result = {"draft_id": draft["id"], "members": draft["members"],
                                             "quarantine_rendered": True, "active_versions": 0}
                            if args.gguf:
                                from hashlib import sha256
                                from knowledge_versions import move_active
                                from release_review import pinned_release_review

                                policy = sha256(b"isolated browser journey only").hexdigest()
                                fields = ("id", "corpus_id", "membership_sha256", "model_revision",
                                          "dense_sha256", "sparse_sha256")
                                attestation = {"schema": "release-review.v1", "operation": "confirm",
                                               "policy_sha256": policy, "gates": {"G1": "PASS", "G2": "PASS"},
                                               "review_reference": "isolated browser fixture",
                                               "target": {field: draft[field] for field in fields}}
                                signed = work_root / "fixture-review.json"
                                signed.write_text(json.dumps(attestation), encoding="utf-8")
                                move_active(db, draft["id"], None, pinned_release_review(
                                    signed, sha256(signed.read_bytes()).hexdigest(), policy, "confirm"))
                                evaluate("location.href='/chat'; true")
                                wait_for("!!document.querySelector('textarea[name=q]')")
                                evaluate("document.querySelector('[name=corpus]').value='upload-dev';"
                                         "document.querySelector('[name=q]').value='آیا کتابخانه امروز باز است؟';"
                                         "document.forms[0].requestSubmit(); true")
                                wait_for("!!document.querySelector('article')")
                                from knowledge_chat import chat_history

                                [turn] = chat_history(db, "upload-dev")
                                assert turn["version_id"] == draft["id"]
                                citations = [citation for claim in turn["result"]["claims"]
                                             for citation in claim["citations"]]
                                upload_result["chat"] = {
                                    "version_id": turn["version_id"], "status": turn["result"]["status"],
                                    "mode": turn["result"]["mode"],
                                    "sources": [citation["source"] for citation in citations],
                                    "expected_source_selected": any(citation["source"] == "library.txt"
                                                                    for citation in citations),
                                }
                        else:
                            wait_for("!!document.querySelector('[name=q]')")
                            home = evaluate("document.documentElement.outerHTML")
                            assert 'dir="rtl"' in home
                            if not args.gguf:
                                assert "فعال" in home
                            question = "ساعت کتابخانه چند است؟" if args.gguf else "کتابخانه"
                            evaluate("document.querySelector('[name=corpus]').value='lifecycle-dev';"
                                     "document.querySelector('[name=q]').value=" + json.dumps(question)
                                     + ";document.forms[0].requestSubmit(); true")
                            if args.gguf:
                                wait_for("!!document.querySelector('article')")
                                rendered = evaluate("document.querySelector('article').innerText")
                                assert "ساعت کتابخانه هشت است." not in rendered
                                if "شاهد کافی پیدا نشد." in rendered:
                                    response_status = "no_evidence"
                                else:
                                    assert " revised.txt" in rendered or "revised.txt" in rendered
                                    assert "ساعت کتابخانه نه است." in rendered
                                    response_status = "answered"
                                evaluate("location.href='/chat?corpus=lifecycle-dev'; true")
                                wait_for("!!document.querySelector('article')")
                                assert evaluate("document.querySelector('article').innerText") == rendered
                            else:
                                wait_for("document.body.innerText.includes('ساعت کتابخانه نه است.')")
                                assert "ساعت کتابخانه هشت است." not in evaluate("document.body.innerText")
                    finally:
                        ws.close()
                finally:
                    process.terminate()
                    process.wait(timeout=10)
        finally:
            server.shutdown()
            thread.join()
    if args.arvan_policy:
        print(json.dumps({"exit": 0, "browser": version, "version_id": saved[0]["version_id"],
                          "history_rows": len(saved), "cases": arvan_result,
                          "cache_only": args.arvan_cache_only},
                         ensure_ascii=False, indent=2))
        return
    if args.e5_upload:
        print(json.dumps({"exit": 0, "browser": version, "upload": upload_result}, indent=2))
        return
    print(json.dumps({"exit": 0, "browser": version, "rtl_form": True,
                      "active_content_rendered": True, "old_content_absent": True,
                      "local_chat_and_history": bool(args.gguf),
                      "generation_status": response_status if args.gguf else None}, indent=2))


if __name__ == "__main__":
    raise SystemExit(run_experiment(main))
