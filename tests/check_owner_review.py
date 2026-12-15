"""Exercise both real loopback review forms with clearly labelled fixture votes."""

import json
from pathlib import Path
import signal
import subprocess
import sys
from tempfile import TemporaryDirectory
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
PACKETS = ROOT / "docs/reports/execution/lr01-review"


def submit(url, fields):
    try:
        with urlopen(url, urlencode(fields).encode(), timeout=10) as result:
            return result.status, result.headers, result.read()
    except HTTPError as exc:
        return exc.code, exc.headers, exc.read()


def fixture_votes(packet, generation):
    data = {"reviewer": "fixture only — not human review"}
    for case in packet["cases"]:
        key = case["id"]
        data[f"{key}:status"] = "unresolved"
        data[f"{key}:note"] = "نمونهٔ آزمون قرارداد"
        if generation:
            for response in case["responses"]:
                prefix = f'{key}:{response["id"]}'
                data.update({f"{prefix}:decision": "clarify", f"{prefix}:critical": "0", f"{prefix}:safety": "na"})
                for i, block in enumerate(response["blocks"]):
                    for j, _ in enumerate(block["references"]):
                        data[f"{prefix}:cite:{i}:{j}"] = "0"
        else:
            data.update({f"{key}:{row['handle']}": "0" for row in case["candidates"]})
    return data


def check(path, pin, generation):
    packet = json.loads(path.read_bytes())
    command = [sys.executable, "-B", str(ROOT / "review_portal.py"), "--packet", str(path), "--sha256", pin]
    proc = subprocess.Popen([*command, "--port", "0"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        url = proc.stdout.readline().strip()
        assert url.startswith("http://127.0.0.1:")
        with urlopen(url, timeout=10) as res:
            form = res.read().decode()
        assert 'dir="rtl"' in form and 'prior_gold' not in form and "fixture only" not in form
        if generation:
            assert "اجزای لازم پاسخ" in form and "دلالت شاهد" in form
        assert submit(url, {"reviewer": "incomplete"})[0] == 400
        values = fixture_votes(packet, generation)
        status, headers, raw = submit(url, values)
        assert status == 200 and "attachment" in headers["Content-Disposition"]
        out = json.loads(raw)
        assert out["packet_sha256"] == pin and out["reviewer_reference"].startswith("fixture only")
        if generation:
            case = packet["cases"][0]
            key = f'{case["id"]}:{case["responses"][0]["id"]}:covered'
            assert submit(url, {**values, key: "999"})[0] == 400
        with TemporaryDirectory() as work:
            review = Path(work) / "fixture-review.json"
            review.write_bytes(raw)
            result = json.loads(subprocess.check_output([*command, "--validate", str(review)], text=True))
            assert result["valid"] and result["cases"] == len(packet["cases"])
    finally:
        if proc.poll() is None:
            proc.send_signal(signal.SIGINT)
        proc.communicate(timeout=10)
    assert proc.returncode == 0
    return {"loopback": url, "cases": len(packet["cases"]), "sha256": pin, "valid_export": True}


def main():
    old = json.loads((PACKETS.parent / "2026-12-15_043_LR01_REVIEW.json").read_bytes())["review_sha256"]
    result = {"exit": 0, "retrieval": check(PACKETS / "DEV_REVIEW.json", old, False),
              "generation": check(PACKETS / "GENERATION_DEV_REVIEW.json",
                                  "141e73e6788ab28d3b1d0e9b9a01df6ffc9c01267a5b9874c2934041583a8c67", True),
              "incomplete_and_inconsistent_votes_rejected": True, "human_reviews_received": 0}
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
