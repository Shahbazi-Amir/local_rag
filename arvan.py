"""Arvan Gemini adapter for the shared generation contract."""

from dataclasses import dataclass, field
import json
from pathlib import Path
import re
from time import monotonic
from typing import Callable
from urllib import error, request

from generation import (
    GenerationError, GenerationResult, GenerationTimeout, INSTRUCTIONS,
    OUTPUT_SCHEMA, Usage, resolve_claims,
)


BASE_URL = "https://api.arvancloudai.ir/v1"
ENDPOINT = BASE_URL + "/chat/completions"
MODEL = "Gemini-2.5-Flash-lite"
_SETTINGS = {"ARVAN_GATEWAY_URL", "ARVAN_GATEWAY_MODEL", "ARVAN_GATEWAY_API_KEY"}


@dataclass(frozen=True)
class ArvanSettings:
    model: str
    api_key: str = field(repr=False)

    def __post_init__(self):
        if self.model.casefold() != MODEL.casefold():
            raise ValueError("unexpected Arvan model")
        key = self.api_key
        if not key or not key.isascii() or not key.isprintable() or (
            any(c.isspace() for c in key) or "*" in key or key.startswith("<")
        ):
            raise ValueError("missing or invalid Arvan gateway key")

    @classmethod
    def from_dotenv(cls, path: Path):
        """Read only the dedicated gateway profile, without sourcing the file."""
        values = {}
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            match = re.match(r"^\s*(?:export\s+)?([A-Za-z_]\w*)\s*=\s*(.*)$", line)
            if not match or match[1] not in _SETTINGS:
                continue
            name, value = match.groups()
            if name in values:
                raise ValueError("duplicate Arvan gateway setting")
            if value.startswith(("'", '"')):
                quoted = re.fullmatch(r"""(['"])(.*?)\1(?:\s+#.*|\s*)""", value)
                if quoted is None:
                    raise ValueError("invalid quoting in Arvan gateway setting")
                value = quoted[2]
            else:
                value = re.split(r"\s+#", value, maxsplit=1)[0].strip()
            values[name] = value
        url = values.get("ARVAN_GATEWAY_URL", "").rstrip("/")
        if url not in (BASE_URL, ENDPOINT):
            raise ValueError("unexpected Arvan gateway URL")
        return cls(values.get("ARVAN_GATEWAY_MODEL", ""), values.get("ARVAN_GATEWAY_API_KEY", ""))


class _NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def post_arvan(endpoint, payload, headers, timeout):
    """Single HTTPS POST for a future, explicitly authorized dispatch."""
    if endpoint != ENDPOINT:
        raise GenerationError("unexpected Arvan destination")
    opener = request.build_opener(request.ProxyHandler({}), _NoRedirect())
    req = request.Request(endpoint, json.dumps(payload).encode(), headers, method="POST")
    try:
        with opener.open(req, timeout=timeout) as response:
            if response.status != 200:
                raise GenerationError(f"Arvan HTTP {response.status}")
            body = response.read(1_048_577)
    except error.HTTPError as exc:
        status = exc.code
        exc.close()
        raise GenerationError(f"Arvan HTTP {status}") from None
    except error.URLError as exc:
        if isinstance(exc.reason, TimeoutError):
            raise TimeoutError("Arvan transport timeout") from None
        raise GenerationError("Arvan transport failed") from None
    except TimeoutError:
        raise TimeoutError("Arvan transport timeout") from None
    except OSError:
        raise GenerationError("Arvan transport failed") from None
    if len(body) > 1_048_576:
        raise GenerationError("Arvan response exceeded size limit")
    try:
        return json.loads(body)
    except (ValueError, UnicodeError):
        raise GenerationError("invalid Arvan response encoding") from None


def _envelope_diagnostics(response):
    """Allowlisted shape and counts only, including for rejected replies."""
    obj = response if isinstance(response, dict) else {}
    choices = obj.get("choices")
    choice = choices[0] if isinstance(choices, list) and choices else None
    choice = choice if isinstance(choice, dict) else {}
    message = choice.get("message")
    content = message.get("content") if isinstance(message, dict) else None
    usage = obj.get("usage")
    usage = usage if isinstance(usage, dict) else {}
    details = usage.get("completion_tokens_details")
    details = details if isinstance(details, dict) else {}
    finish = choice.get("finish_reason")
    return {
        "has_model": isinstance(obj.get("model"), str),
        "has_id": isinstance(obj.get("id"), str),
        "choice_count": len(choices) if isinstance(choices, list) else None,
        "finish": finish if finish in ("stop", "length", "content_filter", "tool_calls") else None,
        "content_is_text": isinstance(content, str),
        "json_fence": isinstance(content, str) and content.lstrip().startswith("```json"),
        "usage_counts": {
            name: value for name, value in {
                "prompt_tokens": usage.get("prompt_tokens"),
                "completion_tokens": usage.get("completion_tokens"),
                "total_tokens": usage.get("total_tokens"),
                "reasoning_tokens": usage.get("reasoning_tokens"),
                "nested_reasoning_tokens": details.get("reasoning_tokens"),
            }.items() if type(value) is int and value >= 0
        },
    }


@dataclass(frozen=True)
class ArvanGemini:
    settings: ArvanSettings
    send: Callable[[str, dict, dict, float], dict] = field(repr=False)

    def payload(self, req):
        evidence = [{"id": item.id, "text": item.quote} for item in req.evidence]
        return {
            "model": self.settings.model,
            "messages": [
                {"role": "system", "content": INSTRUCTIONS + " Return only JSON matching: "
                 + json.dumps(OUTPUT_SCHEMA, separators=(",", ":"))},
                {"role": "user", "content": json.dumps(
                    {"question": req.question, "evidence": evidence}, ensure_ascii=False)},
            ],
            "max_tokens": req.max_output_tokens,
            "temperature": 0,
            "stream": False,
        }

    def generate(self, req):
        start = monotonic()
        try:
            response = self.send(ENDPOINT, self.payload(req), {
                "Authorization": "apikey " + self.settings.api_key,
                "Content-Type": "application/json",
            }, req.timeout_seconds)
        except TimeoutError:
            raise GenerationTimeout("Arvan deadline exceeded; dispatch may be unknown") from None
        if monotonic() - start >= req.timeout_seconds:
            raise GenerationTimeout("Arvan deadline exceeded; dispatch may be unknown")
        try:
            model, response_id = response["model"], response["id"]
            if not isinstance(model, str) or model.casefold() != self.settings.model.casefold():
                raise GenerationError("unexpected Arvan response model")
            if not isinstance(response_id, str) or not response_id.strip():
                raise GenerationError("missing Arvan response ID")
            choices = response["choices"]
            if not isinstance(choices, list) or len(choices) != 1:
                raise GenerationError("expected one Arvan choice")
            choice = choices[0]
            if choice["finish_reason"] != "stop" or choice["message"].get("refusal"):
                raise GenerationError("Arvan answer did not finish normally")
            message = choice["message"]
            if any(message.get(name) not in (None, "")
                   for name in ("reasoning", "reasoning_content", "thinking")):
                raise GenerationError("Arvan exposed reasoning content")
            content = message["content"]
            if not isinstance(content, str):
                raise GenerationError("invalid Arvan answer content")
            # Refuse a reflected credential instead of returning it to the caller.
            if any(self.settings.api_key in value for value in (content, response_id)):
                raise GenerationError("unexpected credential in Arvan response")
            if re.search(r"<\s*/?\s*(think|thinking|reasoning)\b", content, re.I):
                raise GenerationError("Arvan exposed reasoning markup")
            fence = re.fullmatch(r"```json[ \t]*\r?\n(.*?)\r?\n```", content.strip(), re.S)
            payload = json.loads(fence[1] if fence else content)
            usage = response["usage"]
            counts = usage["prompt_tokens"], usage["completion_tokens"]
            if any(type(n) is not int or n < 0 for n in counts):
                raise GenerationError("invalid Arvan token usage")
            details = usage.get("completion_tokens_details", {})
            if not isinstance(details, dict):
                raise GenerationError("invalid Arvan reasoning usage")
            reported = [part["reasoning_tokens"] for part in (details, usage)
                        if "reasoning_tokens" in part]
            if any(type(n) is not int or n < 0 for n in reported) or len(set(reported)) > 1:
                raise GenerationError("invalid or conflicting Arvan reasoning usage")
            reasoning = reported[0] if reported else None
            if counts[1] > req.max_output_tokens:
                raise GenerationError("Arvan exceeded requested output token cap")
            status, claims = resolve_claims(payload, req)
            if any(self.settings.api_key in claim.text for claim in claims):
                raise GenerationError("unexpected credential in Arvan response")
        except GenerationError as exc:
            exc.arvan_diagnostics = _envelope_diagnostics(response)
            raise
        except (KeyError, TypeError, ValueError, AttributeError):
            failure = GenerationError("invalid Arvan response envelope")
            failure.arvan_diagnostics = _envelope_diagnostics(response)
            raise failure from None
        return GenerationResult("arvan", model, status, claims, "generative",
                                Usage(*counts, reasoning), response_id)
