from dataclasses import replace
import json
from time import sleep
import unittest
from unittest.mock import Mock, patch

from generation import (
    GenerationError, GenerationRequest, GenerationTimeout, LocalExtractive,
    OpenAIResponses, OPENAI_ENDPOINT, adapt_pilot,
)
from local_rag import Chunk


MODEL = "gpt-5.4-mini-2026-03-17"
FIRST = Chunk("a", "library.txt", "hash", 1, 0, 5, "سه‌شنبه")
SECOND = Chunk("b", "garden.txt", "hash", 1, 0, 5, "جمعه")
REQUEST = GenerationRequest("چه روزهایی؟", (FIRST, SECOND), 20, 256)


def response(status="answered", claims=None):
    if claims is None:
        claims = [{"text": "سه‌شنبه و جمعه", "evidence_ids": ["a", "b"]}]
    return {
        "id": "resp_mock", "status": "completed", "model": MODEL,
        "usage": {"input_tokens": 40, "output_tokens": 12},
        "output": [{"type": "message", "content": [{"type": "output_text",
                    "text": json.dumps({"status": status, "claims": claims})}]}],
    }


class GenerationContractTest(unittest.TestCase):
    def test_api_resolves_multiple_citations_without_sending_locators(self):
        send = Mock(return_value=response())
        adapter = OpenAIResponses(MODEL, send)
        result = adapter.generate(REQUEST)
        send.assert_called_once_with(OPENAI_ENDPOINT, adapter.payload(REQUEST), 20)
        payload = send.call_args.args[1]
        self.assertNotIn("library.txt", payload["input"])
        self.assertIs(payload["store"], False)
        self.assertEqual(payload["max_output_tokens"], 256)
        self.assertEqual(result.claims[0].citations, (FIRST, SECOND))
        self.assertEqual((result.usage.input_tokens, result.usage.output_tokens), (40, 12))
        self.assertEqual(result.provider_response_id, "resp_mock")

    def test_both_backends_abstain(self):
        for backend in (
            OpenAIResponses(MODEL, Mock(return_value=response("no_evidence", []))),
            LocalExtractive("qwen", lambda _: None),
        ):
            result = backend.generate(REQUEST)
            self.assertEqual((result.status, result.claims), ("no_evidence", ()))

    def test_existing_local_selector_binds_to_contract(self):
        with patch("local_rag.select_evidence", return_value="2") as selector:
            result = adapt_pilot(object(), "qwen").generate(REQUEST)
        selector.assert_called_once()
        self.assertEqual(result.claims[0].citations, (SECOND,))
        self.assertEqual(result.claims[0].text, SECOND.quote)
        self.assertEqual(result.mode, "extractive")

    def test_unknown_id_and_status_mismatch_fail(self):
        for payload in (
            response(claims=[{"text": "test", "evidence_ids": ["unknown"]}]),
            response("no_evidence"),
            response(claims=[]),
        ):
            send = Mock(return_value=payload)
            with self.assertRaises(GenerationError):
                OpenAIResponses(MODEL, send).generate(REQUEST)
            send.assert_called_once()

    def test_timeout_does_not_retry(self):
        send = Mock(side_effect=TimeoutError)
        with self.assertRaises(GenerationTimeout):
            OpenAIResponses(MODEL, send).generate(REQUEST)
        send.assert_called_once()

    def test_local_late_result_is_rejected(self):
        def slow(_):
            sleep(0.01)
            return "a"
        with self.assertRaises(GenerationTimeout):
            LocalExtractive("qwen", slow).generate(replace(REQUEST, timeout_seconds=0.001))

    def test_incomplete_malformed_refusal_and_wrong_model_fail(self):
        malformed = response()
        malformed["output"][0]["content"][0]["text"] = "{"
        refusal = response()
        refusal["output"][0]["content"][0]["type"] = "refusal"
        for payload in ({"status": "incomplete"}, malformed, refusal,
                        {**response(), "model": "unexpected"}):
            with self.assertRaises(GenerationError):
                OpenAIResponses(MODEL, Mock(return_value=payload)).generate(REQUEST)

    def test_duplicate_evidence_and_invalid_budget_fail_before_dispatch(self):
        for change in ({"evidence": (FIRST, FIRST)}, {"timeout_seconds": float("inf")},
                       {"max_output_tokens": 0}):
            with self.assertRaises(ValueError):
                replace(REQUEST, **change)

    def test_local_selector_context_error_is_not_an_abstention(self):
        with patch("local_rag.select_evidence", side_effect=ValueError("context")):
            with self.assertRaises(GenerationError):
                adapt_pilot(object(), "qwen").generate(REQUEST)


if __name__ == "__main__":
    unittest.main()
