import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
from urllib import error

from arvan import ArvanGemini, ArvanSettings, BASE_URL, ENDPOINT, MODEL, post_arvan
from generation import GenerationError, GenerationRequest, GenerationTimeout
from local_rag import Chunk


KEY = "synthetic-gateway-credential"
CHUNK = Chunk("e1", "fixture.txt", "hash", 1, 0, 3, "سه‌شنبه")
REQUEST = GenerationRequest("چه روزی؟", (CHUNK,), 20, 128)
PROFILE = f"ARVAN_GATEWAY_URL={BASE_URL}\nARVAN_GATEWAY_MODEL={MODEL}\n"


def reply(content=None, *, finish="stop"):
    if content is None:
        content = json.dumps({"status": "answered", "claims": [
            {"text": "سه‌شنبه", "evidence_ids": ["e1"]},
        ]})
    return {"model": MODEL, "id": "test-response", "choices": [{
        "message": {"content": content}, "finish_reason": finish,
    }], "usage": {"prompt_tokens": 72, "completion_tokens": 12}}


class ArvanAdapterTest(unittest.TestCase):
    def settings(self, text):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / ".env"
            path.write_text(text, encoding="utf-8")
            return ArvanSettings.from_dotenv(path)

    def test_gateway_only_and_no_repr_leak(self):
        settings = self.settings(PROFILE + f"ARVAN_GATEWAY_API_KEY='{KEY}' # local\n"
                                 "ARVAN_AI_API_KEY=unrelated\n")
        self.assertEqual(settings.api_key, KEY)
        self.assertNotIn(KEY, repr(settings))
        with self.assertRaises(ValueError):
            self.settings(PROFILE + "ARVAN_AI_API_KEY=unrelated\n")

    def test_duplicate_bad_host_and_wrong_model_rejected(self):
        for profile in (
            PROFILE + "ARVAN_GATEWAY_URL=https://other.invalid/v1\n",
            PROFILE.replace(BASE_URL, "https://api.arvancloudai.ir.evil.invalid/v1"),
            PROFILE.replace(MODEL, "other-model"),
        ):
            with self.assertRaises(ValueError):
                self.settings(profile + f"ARVAN_GATEWAY_API_KEY={KEY}\n")

    def test_generation_is_one_dispatch_and_resolves_citation_locally(self):
        send = Mock(return_value=reply())
        result = ArvanGemini(ArvanSettings(MODEL, KEY), send).generate(REQUEST)
        send.assert_called_once()
        endpoint, payload, headers, timeout = send.call_args.args
        self.assertEqual((endpoint, timeout), (ENDPOINT, 20))
        self.assertEqual(headers["Authorization"], "apikey " + KEY)
        self.assertEqual(payload["max_tokens"], 128)
        self.assertNotIn("fixture.txt", json.dumps(payload))
        self.assertNotIn(KEY, json.dumps(payload))
        self.assertEqual(result.claims[0].citations, (CHUNK,))
        self.assertEqual(result.usage.output_tokens, 12)

    def test_timeout_does_not_retry(self):
        send = Mock(side_effect=TimeoutError(KEY))
        with self.assertRaises(GenerationTimeout) as raised:
            ArvanGemini(ArvanSettings(MODEL, KEY), send).generate(REQUEST)
        self.assertNotIn(KEY, str(raised.exception))
        send.assert_called_once()

    def test_invalid_claim_finish_usage_and_model_fail_closed(self):
        for response in (
            reply('{"status":"answered","claims":[{"text":"x","evidence_ids":["bad"]}]}'),
            reply(finish="length"),
            reply(content=KEY),
            {**reply(), "usage": None},
            {**reply(), "usage": {"prompt_tokens": 0, "completion_tokens": 129}},
            {**reply(), "model": "unexpected"},
        ):
            with self.assertRaises(GenerationError) as raised:
                ArvanGemini(ArvanSettings(MODEL, KEY), Mock(return_value=response)).generate(REQUEST)
            self.assertNotIn(KEY, str(raised.exception))

    def test_no_evidence(self):
        result = ArvanGemini(ArvanSettings(MODEL, KEY), Mock(return_value=reply(
            '{"status":"no_evidence","claims":[]}',
        ))).generate(REQUEST)
        self.assertEqual((result.status, result.claims), ("no_evidence", ()))

    def test_http_error_is_sanitized_and_redirect_is_not_followed(self):
        with patch("arvan.request.build_opener") as build:
            build.return_value.open.side_effect = error.HTTPError(ENDPOINT, 302, KEY, {}, None)
            with self.assertRaisesRegex(GenerationError, "^Arvan HTTP 302$"):
                post_arvan(ENDPOINT, {}, {"Authorization": "apikey " + KEY}, 10)
            proxy, redirect = build.call_args.args
            self.assertEqual(proxy.proxies, {})
            self.assertIsNone(redirect.redirect_request())
            build.return_value.open.assert_called_once()
