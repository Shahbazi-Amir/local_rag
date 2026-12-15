"""Ensure an unapproved version or changed quote cannot reach the gateway."""

from dataclasses import replace
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from arvan import ArvanGemini, ArvanSettings, MODEL
from arvan_chat import ArvanChat, chunk_pin
from generation import GenerationError
from local_rag import Chunk
from pilot_budget import Budget


def main():
    transport = Mock()
    adapter = ArvanGemini(ArvanSettings(MODEL, "fixture"), transport)
    policy = Budget(4096, 512, 512, 320000, 1280000, 1280000, 999999)
    with TemporaryDirectory() as work:
        ledger = Path(work) / "usage.sqlite3"
        source = Chunk("id", "public.txt", "a" * 64, 1, 0, 4, "متن")
        chat = ArvanChat(adapter, ledger, policy, "canary", {"allowed": {"id": chunk_pin(source)}}, 4096)
        for version, evidence in [("denied", source), ("allowed", replace(source, quote="changed"))]:
            try:
                chat("پرسش", [(evidence, 1)], version)
            except GenerationError:
                pass
            else:
                raise AssertionError("unapproved context accepted")
        assert chat("پرسش", [], "allowed").status == "no_evidence"
        scanned = replace(source, part="page:1:ocr-block:1")
        legacy = replace(chat, versions={"allowed": {"id": chunk_pin(scanned)}})
        assert legacy("پرسش", [(scanned, 1)], "allowed").status == "no_evidence"
        transport.assert_not_called()
        assert not ledger.exists()
    print("egress guard, quote tamper, and empty evidence: exit 0")


if __name__ == "__main__":
    main()
