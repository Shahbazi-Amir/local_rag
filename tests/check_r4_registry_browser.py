"""Start the loopback WSGI server and verify actual Chromium rendering."""
import argparse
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
    args = parser.parse_args()
    version = subprocess.check_output([str(args.browser), "--version"], text=True).strip()
    with make_server("127.0.0.1", 0, application(args.db)) as server:
        thread = Thread(target=server.serve_forever)
        thread.start()
        try:
            with TemporaryDirectory() as work:
                base = f"http://127.0.0.1:{server.server_port}"

                from websocket import create_connection

                process = subprocess.Popen(
                    [str(args.browser), "--headless", "--disable-gpu",
                     "--disable-background-networking", "--no-first-run",
                     f"--user-data-dir={work}", "--remote-debugging-port=0", base],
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
                            deadline = monotonic() + 10
                            while monotonic() < deadline:
                                if evaluate(expression):
                                    return
                                sleep(0.1)
                            raise AssertionError("browser condition did not become true")

                        wait_for("!!document.querySelector('input[name=q]')")
                        home = evaluate("document.documentElement.outerHTML")
                        assert 'dir="rtl"' in home and "فعال" in home
                        evaluate("document.querySelector('[name=corpus]').value='lifecycle-dev';"
                                 "document.querySelector('[name=q]').value='کتابخانه';"
                                 "document.forms[0].requestSubmit(); true")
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
                      "active_content_rendered": True, "old_content_absent": True}, indent=2))


if __name__ == "__main__":
    main()
