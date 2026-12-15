from dataclasses import replace
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import Mock

from arvan import ArvanGemini, ArvanSettings, MODEL
from arvan_pilot import build_cases, canonical, verify_approval
from generation import GenerationError, GenerationResult, Usage
from pilot_budget import Budget, checkpoint_totals, reconcile_unknown, run_once
from test_arvan import REQUEST, reply


POLICY = Budget(3000, 512, 512, 320000, 1280000, None, 10000)
RESULT = GenerationResult("arvan", MODEL, "no_evidence", (), "generative", Usage(100, 30, 10))


class BudgetTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.ledger = Path(temp.name) / "ledger.sqlite"

    def test_completed_checkpoint_reused_and_cost_exact(self):
        send = Mock(return_value=RESULT)
        first = run_once(self.ledger, "a", POLICY, send)
        self.assertEqual(first, run_once(self.ledger, "a", POLICY, send))
        self.assertEqual(first["rated_cost_rial"], "70.4")
        self.assertIsNone(first["provider_charge_rial"])
        send.assert_called_once()

    def test_separate_reasoning_and_reservation(self):
        separate = replace(POLICY, reasoning_per_million_rial=1280000)
        self.assertEqual(separate.rated_usage(RESULT.usage), 83_200_000)
        self.assertGreater(separate.reservation, POLICY.reservation)

    def test_unknown_reserve_counts_but_does_not_globally_block(self):
        send = Mock(side_effect=TimeoutError)
        with self.assertRaises(TimeoutError):
            run_once(self.ledger, "a", POLICY, send)
        run_once(self.ledger, "b", POLICY, Mock(return_value=RESULT))
        self.assertEqual(checkpoint_totals(self.ledger)["attempts"], {"complete": 1, "unknown": 1})
        limited = replace(POLICY, approved_total_rial=2000)
        other = Mock()
        with self.assertRaisesRegex(GenerationError, "budget"):
            run_once(self.ledger, "c", limited, other)
        other.assert_not_called()
        with self.assertRaises(GenerationError):
            run_once(self.ledger, "a", POLICY, send)
        send.assert_called_once()

    def test_overrun_blocks_new_dispatch(self):
        send = Mock(return_value=replace(RESULT, usage=Usage(3001, 1, 0)))
        with self.assertRaises(GenerationError):
            run_once(self.ledger, "a", POLICY, send)
        with self.assertRaisesRegex(GenerationError, "overrun"):
            run_once(self.ledger, "b", POLICY, send)
        send.assert_called_once()

    def test_pending_blocks_concurrent_dispatch_and_timeout_keeps_checkpoint(self):
        other = Mock()

        def dispatch():
            with self.assertRaisesRegex(GenerationError, "pending or overrun"):
                run_once(self.ledger, "b", POLICY, other)
            raise TimeoutError

        with self.assertRaises(TimeoutError):
            run_once(self.ledger, "a", POLICY, dispatch)
        with self.assertRaises(GenerationError):
            run_once(self.ledger, "a", POLICY, other)
        other.assert_not_called()

    def test_canary_and_total_budget_gate(self):
        other = Mock()
        with self.assertRaisesRegex(GenerationError, "canary"):
            run_once(self.ledger, "b", POLICY, other, prerequisite="a")
        with self.assertRaisesRegex(GenerationError, "budget"):
            run_once(self.ledger, "a", replace(POLICY, approved_total_rial=1), other)
        other.assert_not_called()

    def test_manifest_binds_budget_and_requires_evidence(self):
        adapter = ArvanGemini(ArvanSettings(MODEL, "fixture-only"), Mock())
        manifest, cases = build_cases(adapter)
        approval = {
            "manifest_sha256": hashlib.sha256(canonical(manifest)).hexdigest(),
            "phase": "canary", "billing_unit": "IRR",
            "tariff_evidence": "test", "token_bound_evidence": "test",
            "owner_approval_reference": "test",
            "budget": dict(vars(POLICY)),
        }
        self.assertEqual(len(cases), 12)
        self.assertEqual(verify_approval(approval, manifest, cases, "canary"), POLICY)
        with self.assertRaises(GenerationError):
            verify_approval(approval, manifest, cases, "batch")
        with self.assertRaises(GenerationError):
            verify_approval({**approval, "tariff_evidence": ""}, manifest, cases, "canary")
        adapter.send.assert_not_called()

    def test_contingency_is_counted_after_completion(self):
        guarded = replace(POLICY, contingency_percent=25)
        self.assertEqual(guarded.reservation, POLICY.reservation * 5 // 4)
        receipt = run_once(self.ledger, "a", guarded, Mock(return_value=RESULT))
        self.assertEqual(receipt["rated_cost_rial"], "70.4")
        self.assertEqual(receipt["provisional_budget_debit_rial"], "88")

    def test_rejected_envelope_retains_only_diagnostic_shape(self):
        response = reply()
        response["choices"][0]["message"]["content"] = "unstructured private data"
        adapter = ArvanGemini(ArvanSettings(MODEL, "fixture-only"), Mock(return_value=response))
        with self.assertRaises(GenerationError):
            run_once(self.ledger, "bad", POLICY, lambda: adapter.generate(REQUEST))
        with sqlite3.connect(self.ledger) as db:
            state, stored = db.execute("SELECT state, receipt FROM attempts").fetchone()
        self.assertEqual(state, "unknown")
        self.assertNotIn("unstructured private data", stored)
        self.assertEqual(json.loads(stored)["envelope"]["usage_counts"]["prompt_tokens"], 72)

    def test_rejected_answer_keeps_rated_usage_without_unlocking_batch(self):
        response = reply("not JSON")
        response["usage"]["completion_tokens_details"] = {"reasoning_tokens": 0}
        adapter = ArvanGemini(ArvanSettings(MODEL, "fixture-only"), Mock(return_value=response))
        with self.assertRaises(GenerationError):
            run_once(self.ledger, "rejected", POLICY, lambda: adapter.generate(REQUEST))
        with sqlite3.connect(self.ledger) as db:
            state, debit, data = db.execute("SELECT state,rated,receipt FROM attempts").fetchone()
        self.assertEqual(state, "rejected_rated")
        self.assertGreater(debit, 0)
        self.assertEqual(json.loads(data)["validated_usage"]["reasoning_tokens"], 0)
        blocked = Mock()
        with self.assertRaisesRegex(GenerationError, "canary checkpoint"):
            run_once(self.ledger, "batch", POLICY, blocked, "rejected")
        blocked.assert_not_called()

    def test_reconciled_actual_charge_retained_and_same_key_never_replayed(self):
        send = Mock(side_effect=TimeoutError)
        with self.assertRaises(TimeoutError):
            run_once(self.ledger, "a", POLICY, send)
        reconcile_unknown(self.ledger, "a", Decimal("9200.25"), "verified panel fixture")
        with self.assertRaisesRegex(GenerationError, "cannot be retried"):
            run_once(self.ledger, "a", POLICY, send)
        with self.assertRaisesRegex(GenerationError, "budget"):
            run_once(self.ledger, "b", POLICY, send)
        send.assert_called_once()

    def test_unknown_reserve_not_confused_with_verified_billing(self):
        send = Mock(side_effect=TimeoutError)
        with self.assertRaises(TimeoutError):
            run_once(self.ledger, "a", POLICY, send)
        totals = checkpoint_totals(self.ledger)
        self.assertEqual(totals["attempts"], {"unknown": 1})
        self.assertIsNone(totals["verified_panel_rial"])
        self.assertNotEqual(totals["unresolved_reserve_rial"], "0")
        reconcile_unknown(self.ledger, "a", Decimal("12.34"), "verified panel fixture")
        totals = checkpoint_totals(self.ledger)
        self.assertEqual(totals["unresolved_reserve_rial"], "0")
        self.assertEqual(totals["verified_panel_rial"], "12.34")

    def test_finance_nested_reasoning_not_charged_twice(self):
        response = reply()
        response["usage"].update(total_tokens=84, completion_tokens_details={"reasoning_tokens": 2})
        adapter = ArvanGemini(ArvanSettings(MODEL, "fixture-only"), Mock(return_value=response))
        usage = adapter.generate(REQUEST).usage
        self.assertTrue(usage.reasoning_in_completion)
        separate_reservation = replace(POLICY, reasoning_per_million_rial=1280000)
        self.assertEqual(separate_reservation.rated_usage(usage), POLICY.rated_usage(usage))
        response["usage"]["completion_tokens_details"]["reasoning_tokens"] = 13
        with self.assertRaisesRegex(GenerationError, "nested reasoning exceeds"):
            adapter.generate(REQUEST)

    def test_error_identifies_missing_field_or_invalid_json_without_raw_content(self):
        bad = reply()
        bad.pop("id")
        adapter = ArvanGemini(ArvanSettings(MODEL, "fixture-only"), Mock(return_value=bad))
        with self.assertRaisesRegex(GenerationError, "missing Arvan response ID"):
            adapter.generate(REQUEST)
        adapter.send.return_value = reply("not JSON")
        with self.assertRaisesRegex(GenerationError, "content is not valid JSON"):
            adapter.generate(REQUEST)

    def test_exact_json_fence_keeps_citation_validation(self):
        response = reply()
        message = response["choices"][0]["message"]
        message["content"] = "```json\n" + message["content"] + "\n```"
        adapter = ArvanGemini(ArvanSettings(MODEL, "fixture-only"), Mock(return_value=response))
        self.assertEqual(adapter.generate(REQUEST).status, "answered")
        message["content"] = message["content"].replace("e1", "unknown")
        with self.assertRaises(GenerationError):
            adapter.generate(REQUEST)

    def test_provider_reasoning_counts_validated_without_returning_reasoning_text(self):
        response = reply()
        response["usage"]["completion_tokens_details"] = {"reasoning_tokens": 2}
        response["usage"]["reasoning_tokens"] = 2
        adapter = ArvanGemini(ArvanSettings(MODEL, "fixture-only"), Mock(return_value=response))
        self.assertEqual(adapter.generate(REQUEST).usage.reasoning_tokens, 2)
        response["usage"]["reasoning_tokens"] = 3
        with self.assertRaisesRegex(GenerationError, "reasoning"):
            adapter.generate(REQUEST)
        response["choices"][0]["message"]["reasoning_content"] = "private work"
        with self.assertRaisesRegex(GenerationError, "exposed reasoning"):
            adapter.generate(REQUEST)
