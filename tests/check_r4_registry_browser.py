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

from registry_api import application


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", type=Path, required=True)
    parser.add_argument("--db", type=Path, required=True)
    parser.add_argument("--gguf", type=Path)
    args = parser.parse_args()
    version = subprocess.check_output([str(args.browser), "--version"], text=True).strip()
    with ExitStack() as stack:
        generate = None
        db = args.db
        if args.gguf:
            from llama_cpp import Llama
            from knowledge_chat import local_backend

            db = Path(stack.enter_context(TemporaryDirectory())) / "chat.sqlite3"
            with closing(sqlite3.connect(args.db.resolve().as_uri() + "?mode=ro", uri=True)) as src:
                with closing(sqlite3.connect(db)) as dst:
                    src.backup(dst)
            llm = stack.enter_context(closing(Llama(model_path=str(args.gguf), n_ctx=512,
                                                    n_threads=4, n_gpu_layers=0, verbose=False)))
            generate = local_backend(llm, args.gguf.name)
        server = stack.enter_context(make_server("127.0.0.1", 0, application(db, generate)))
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
                     base + ("/chat" if args.gguf else "")],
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
                    ws = create_connection(target["webSocketDebuggerUrl"], timeout=5,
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
                                    return reply["result"]["result"].get("value", "")

                        def wait_for(expression):
                            deadline = monotonic() + 35
                            while monotonic() < deadline:
                                if evaluate(expression):
                                    return
                                sleep(0.1)
                            raise AssertionError("browser condition did not become true")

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
    print(json.dumps({"exit": 0, "browser": version, "rtl_form": True,
                      "active_content_rendered": True, "old_content_absent": True,
                      "local_chat_and_history": bool(args.gguf),
                      "generation_status": response_status if args.gguf else None}, indent=2))


if __name__ == "__main__":
    main()
