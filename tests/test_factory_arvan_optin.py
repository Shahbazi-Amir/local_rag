"""Factory's explicit external profile: no real transport or credentials."""
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from unittest.mock import Mock, patch
from urllib.request import build_opener, ProxyHandler

from arvan import ArvanGemini, ArvanSettings, MODEL
from arvan_chat import ArvanChat, verify_existing_chat_ledger
from generation import VERSION
import owner_pilot
import registry_api


def ledger_at(path, state="complete", key="approved-canary"):
    with sqlite3.connect(path) as db:
        db.execute("""CREATE TABLE attempts (key TEXT PRIMARY KEY, state TEXT NOT NULL,
                   reserved INTEGER NOT NULL, rated INTEGER, receipt TEXT)""")
        db.execute("INSERT INTO attempts VALUES (?, ?, ?, ?, ?)", (
            key, state, 1000, 10,
            json.dumps({"backend": "arvan", "model": MODEL, "version": VERSION,
                        "provider_response_id": "test-not-live"})))


class FactoryArvanOptInTests(unittest.TestCase):
    def invoke(self, *args):
        with patch.object(sys, "argv", ["owner_pilot.py", *map(str, args)]):
            owner_pilot.main()

    def test_partial_or_mixed_api_arguments_rejected_before_workspace(self):
        with TemporaryDirectory() as work:
            root = Path(work)
            policy = root / "policy.json"
            policy.write_text("{}")
            ledger = root / "existing.sqlite3"
            ledger_at(ledger)
            forms = [
                ["--arvan-policy", str(policy)],
                ["--arvan-policy-sha", "a" * 64],
                ["--arvan-ledger", str(ledger)],
                ["--e5", "model", "--arvan-policy", str(policy), "--arvan-policy-sha", "a"*64],
                ["--arvan-policy", str(policy), "--arvan-policy-sha", "a"*64, "--arvan-ledger", str(ledger)],
                ["--e5", "model", "--arvan-policy", str(policy), "--arvan-policy-sha", "bad", "--arvan-ledger", str(ledger)],
                ["--e5", "model", "--arvan-policy", str(policy), "--arvan-policy-sha", "a"*64, "--arvan-ledger", str(root/"missing.db")],
                ["--e5", "model", "--gguf", "model.gguf", "--arvan-policy", str(policy),
                 "--arvan-policy-sha", "a"*64, "--arvan-ledger", str(ledger)],
            ]
            for n, form in enumerate(forms):
                target = root / f"factory-{n}"
                with self.subTest(n=n), self.assertRaises(SystemExit), patch("registry_api.main") as start:
                    self.invoke("factory", "--workspace", target, *form)
                start.assert_not_called()
                self.assertFalse(target.exists())

    def test_explicit_ledger_read_only_and_matching_canary(self):
        with TemporaryDirectory() as work:
            root = Path(work)
            real = root / "existing.sqlite3"
            ledger_at(real)
            before = real.read_bytes()
            verify_existing_chat_ledger(real, "approved-canary")
            self.assertEqual(real.read_bytes(), before)
            with self.assertRaisesRegex(ValueError, "canary checkpoint"):
                verify_existing_chat_ledger(real, "different")
            pending = root / "pending.sqlite3"
            ledger_at(pending, "pending")
            with self.assertRaisesRegex(ValueError, "canary checkpoint"):
                verify_existing_chat_ledger(pending, "approved-canary")
            missing = root / "absent.sqlite3"
            with self.assertRaises(ValueError):
                verify_existing_chat_ledger(missing, "approved-canary")
            self.assertFalse(missing.exists())

    def test_explicit_mode_reaches_real_factory_http_with_existing_ledger(self):
        with TemporaryDirectory() as work:
            root = Path(work)
            policy = root / "policy.json"
            policy.write_text("{}")
            pin = sha256(policy.read_bytes()).hexdigest()
            ledger = root / "shared.sqlite3"
            ledger_at(ledger)
            before = ledger.read_bytes()
            workspace = root / "factory"
            transport = Mock()
            approved = ArvanChat(ArvanGemini(ArvanSettings(MODEL, "fixture-not-a-key"), transport),
                                 ledger, None, "approved-canary", {"approved-version": {}}, 1024)

            def inspect_server(server, entry):
                self.assertEqual(entry, "/")
                thread = Thread(target=server.serve_forever, daemon=True)
                thread.start()
                url = f"http://127.0.0.1:{server.server_port}"
                opener = build_opener(ProxyHandler({}))
                try:
                    state = json.loads(opener.open(url + "/factory/api/state", timeout=10).read())
                    self.assertTrue(state["gemini"] and state["generation_configured"])
                    self.assertTrue(state["index_configured"])
                    self.assertFalse(state["model_loaded"])
                    chat = opener.open(url + "/chat", timeout=10).read().decode()
                    self.assertIn("درگاه آروان ارسال", chat)
                finally:
                    server.shutdown()
                    thread.join(timeout=10)

            # The actual approved policy/key cannot be accessed in CI; only
            # this adapter construction is substituted. Registry, CLI, ledger
            # check, server, UI and lack of outbound dispatch are exercised.
            with patch("arvan_chat.load_arvan_chat", return_value=approved) as load, (
                    patch("owner_pilot.serve_foreground", side_effect=inspect_server)), (
                    patch.dict("os.environ", {"LOCAL_RAG_ARVAN_LEDGER": str(root/"wrong.db")})):
                self.invoke("factory", "--workspace", workspace, "--e5", root/"model",
                            "--arvan-policy", policy, "--arvan-policy-sha", pin,
                            "--arvan-ledger", ledger, "--port", "0")
            load.assert_called_once_with(policy, pin, ledger=ledger)
            transport.assert_not_called()
            self.assertEqual(ledger.read_bytes(), before)
            self.assertFalse((root/"wrong.db").exists())

    def test_factory_does_not_inherit_environment_policy(self):
        with TemporaryDirectory() as work:
            root = Path(work)
            with patch("registry_api.main") as start, patch.dict("os.environ", {
                    "LOCAL_RAG_ARVAN_POLICY": str(root/"unexpected.json"),
                    "LOCAL_RAG_ARVAN_POLICY_SHA": "a"*64,
                    "LOCAL_RAG_ARVAN_LEDGER": str(root/"unexpected.db")}):
                self.invoke("factory", "--workspace", root/"factory", "--port", "0")
            args, kwargs = start.call_args
            self.assertNotIn("--arvan-policy", args[0])
            self.assertNotIn("--arvan-ledger", args[0])
            self.assertFalse(kwargs["allow_env_policy"])

    def test_chat_evidence_prefill_puts_question_in_fragment_only(self):
        from chat_http import _render
        from html.parser import HTMLParser
        from urllib.parse import urlsplit, parse_qs

        class Links(HTMLParser):
            def __init__(self):
                super().__init__()
                self.urls = []
            def handle_starttag(self, tag, attrs):
                if tag == "a":
                    self.urls.append(dict(attrs).get("href", ""))

        question = 'پرسش؟ & <script> "'
        turn = {"question": question, "version_id": "v", "result": {
            "claims": [], "mode": "extractive", "status": "no_evidence"}}
        parser = Links()
        parser.feed(_render("public", [turn], "token", None, True, witness_links=True))
        links = [urlsplit(href) for href in parser.urls if href.startswith("/factory/evidence?")]
        self.assertEqual(len(links), 1)
        self.assertEqual(parse_qs(links[0].query), {"corpus": ["public"]})
        self.assertEqual(parse_qs(links[0].fragment), {"q": [question]})

    def test_bad_policy_pin_rejected_by_real_loader_before_transport(self):
        with TemporaryDirectory() as work:
            root = Path(work)
            policy = root / "policy.json"
            policy.write_text("{}")
            ledger = root / "shared.sqlite3"
            ledger_at(ledger)
            before = ledger.read_bytes()
            with patch("arvan_chat.post_arvan") as transport, self.assertRaisesRegex(
                    ValueError, "policy SHA-256 mismatch"):
                self.invoke("factory", "--workspace", root/"factory", "--e5", root/"model",
                            "--arvan-policy", policy, "--arvan-policy-sha", "0"*64,
                            "--arvan-ledger", ledger, "--port", "0")
            transport.assert_not_called()
            self.assertEqual(ledger.read_bytes(), before)

    def test_registry_rejects_policy_without_explicit_ledger_in_factory(self):
        with TemporaryDirectory() as work:
            root = Path(work)
            with patch("arvan_chat.load_arvan_chat") as load, self.assertRaises(SystemExit):
                registry_api.main(["--db", str(root/"db.sqlite3"), "serve",
                                   "--arvan-policy", str(root/"policy.json"), "--arvan-policy-sha", "a"*64],
                                  owner_pilot=True, factory=True, allow_env_policy=False)
            load.assert_not_called()


if __name__ == "__main__":
    unittest.main()
