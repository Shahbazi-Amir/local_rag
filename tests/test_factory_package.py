"""Exercise the actual CLI and conversion API from a fresh source-only bundle."""
import hashlib
import json
import os
from pathlib import Path
import re
import select
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]


class FactoryPackageTests(unittest.TestCase):
    def test_isolated_package_launch_and_conversion(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            bundles = [root / "one.zip", root / "two.zip"]
            for bundle in bundles:
                subprocess.run([sys.executable, "-B", str(ROOT / "packaging/build_core.py"),
                                "--output", str(bundle)], check=True, capture_output=True, timeout=30)
            self.assertEqual(bundles[0].read_bytes(), bundles[1].read_bytes())
            extracted = root / "source"
            with ZipFile(bundles[0]) as archive:
                manifest = json.loads(archive.read("SOURCE_SHA256.json"))
                self.assertEqual(set(archive.namelist()), set(manifest) | {"SOURCE_SHA256.json"})
                for path, digest in manifest.items():
                    self.assertEqual(hashlib.sha256(archive.read(path)).hexdigest(), digest)
                archive.extractall(extracted)
            self.assertIn("packaging/FACTORY_PILOT_FA.md", manifest)
            pins = (extracted / "docs/m00/reranker-snapshot.sha256").read_text().splitlines()
            self.assertEqual(len(pins), 6)
            self.assertTrue(all(re.fullmatch(r"[a-f0-9]{64}  [\w.]+", row) for row in pins))
            self.assertIn("knowledge_rerank.py", manifest)
            self.assertIn("table_context.py", manifest)
            env = dict(os.environ, LOCAL_RAG_ARVAN_POLICY="/not-present",
                       LOCAL_RAG_ARVAN_POLICY_SHA="invalid", ARVAN_GATEWAY_API_KEY="",
                       HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")
            command = [sys.executable, "-B", "owner_pilot.py", "factory", "--workspace"]
            existing = root / "existing"
            existing.mkdir()
            (existing / "unrelated.txt").write_text("unchanged")
            rejected = subprocess.run(command + [str(existing), "--port", "0"], cwd=extracted,
                                      env=env, capture_output=True, timeout=15)
            self.assertNotEqual(rejected.returncode, 0)
            self.assertEqual([p.name for p in existing.iterdir()], ["unrelated.txt"])
            forbidden = root / "no-gguf-expanded"
            invalid = subprocess.run(command + [str(forbidden), "--local-context-candidates", "9", "--port", "0"],
                                     cwd=extracted, env=env, capture_output=True, timeout=15)
            self.assertNotEqual(invalid.returncode, 0)
            self.assertIn(b"requires --gguf", invalid.stderr)
            self.assertFalse(forbidden.exists())
            badquota=root/"bad-quota"
            invalid=subprocess.run(command+[str(badquota),"--private-quota-mib","4097","--port","0"],
                                   cwd=extracted,env=env,capture_output=True,timeout=15)
            self.assertNotEqual(invalid.returncode,0)
            self.assertFalse(badquota.exists())
            work = root / "factory"
            proc = subprocess.Popen(command + [str(work), "--private-quota-mib", "512", "--port", "0"], cwd=extracted, env=env,
                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            try:
                self.assertTrue(select.select([proc.stdout], [], [], 20)[0], "CLI startup timeout")
                url = proc.stdout.readline().decode().strip().rstrip("/")
                self.assertRegex(url, r"^http://127\.0\.0\.1:\d+$")

                def read(path, body=None, raw=None):
                    payload = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
                    headers = {"X-Factory": token} if payload is not None else {}
                    with urlopen(Request(url + path, data=payload, headers=headers), timeout=10) as response:
                        return response.read()

                with urlopen(url + "/", timeout=10) as response:
                    page = response.read().decode()
                token = re.search(r'name="factory-token" content="([^"]+)"', page)[1]
                for route in ("/", "/versions", "/api/v1/readiness", "/api/v1/drafts",
                              "/api/v1/active", "/api/v1/search", "/factory/api/state"):
                    for headers in ({"Host": "not-local.example"},
                                    {"Origin": "https://not-local.example"},
                                    {"Sec-Fetch-Site": "cross-site"},
                                    {"Sec-Fetch-Site": "same-site"}):
                        with self.assertRaises(HTTPError) as denied:
                            urlopen(Request(url + route, headers=headers), timeout=10)
                        self.assertEqual(denied.exception.code, 403)
                        self.assertNotIn(token.encode(), denied.exception.read())
                with urlopen(Request(url + "/factory/api/state", headers={"Origin": url}), timeout=10) as res:
                    self.assertEqual(res.headers["X-Frame-Options"], "DENY")
                    self.assertEqual(res.headers["Referrer-Policy"], "no-referrer")
                    self.assertEqual(res.headers["Cache-Control"], "no-store")
                    self.assertNotIn("unsafe-inline", res.headers["Content-Security-Policy"])
                with self.assertRaises(HTTPError) as denied:
                    urlopen(Request(url + "/factory/api/corpora", data=b'{"id":"bad","label":"bad"}',
                                    headers={"X-Factory": token, "Origin":"https://not-local.example"}), timeout=10)
                self.assertEqual(denied.exception.code, 403)
                self.assertIn("جست‌وجوی شواهد", read("/chat").decode())
                self.assertIn("نسخه", read("/versions").decode())
                with urlopen(url + "/versions", timeout=10) as res:
                    self.assertEqual(res.headers["Referrer-Policy"], "same-origin")
                for invalid_origin in ("null", "https://not-local.example"):
                    with self.assertRaises(HTTPError) as denied:
                        urlopen(Request(url + "/versions", headers={"Origin":invalid_origin}),timeout=10)
                    self.assertEqual(denied.exception.code,403)
                api = "/factory/api/"
                state = json.loads(read(api + "state"))
                self.assertFalse(state["gemini"] or state["generation_configured"] or state["index_configured"] or state["reranker_configured"])
                self.assertEqual(state["limits"]["private"],512*1024**2)
                self.assertEqual(state["storage"]["limit_bytes"],512*1024**2)
                self.assertEqual(state["storage"]["disk_reserve_bytes"],128*1024**2)
                read(api + "corpora", {"id": "fixture", "label": "آزمایش بسته"})
                job = json.loads(read(api + "jobs", {"corpus": "fixture"}))["id"]
                source = "# آزمون\n\nاین متن صرفاً آزمایشی است.\n".encode()
                read(api + f"jobs/{job}/files?name=fixture.md", raw=source)
                read(api + f"jobs/{job}/start", {})
                deadline = time.monotonic() + 20
                while time.monotonic() < deadline:
                    current = json.loads(read(api + f"jobs/{job}"))
                    if current["phase"] in ("converted", "failed", "cancelled", "interrupted"):
                        break
                    time.sleep(.1)
                self.assertEqual(current["phase"], "converted", current)
                state = json.loads(read(api + "state"))
                self.assertEqual(len(state["documents"]), 1)
                ident = state["documents"][0]["id"]
                self.assertEqual(read(api + f"docs/{ident}/markdown"), source)
                self.assertFalse(state["model_loaded"])
                self.assertFalse((work / "registry.sqlite3").exists())
            finally:
                if proc.poll() is None:
                    proc.send_signal(signal.SIGINT)
                try:
                    stdout, stderr = proc.communicate(timeout=10)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.communicate()
                    raise
                self.assertEqual(proc.returncode, 0, (stdout, stderr))
