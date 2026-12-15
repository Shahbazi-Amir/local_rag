"""Validate blind packet rendering and complete JSON export without real votes."""

from io import BytesIO
import json
from pathlib import Path
import sys
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from review_portal import application, load_packet, validate_review


def main():
    report = ROOT / "docs/reports/execution"
    receipt = json.loads((report / "2026-12-15_043_LR01_REVIEW.json").read_bytes())
    pin = receipt["review_sha256"]
    path = report / "lr01-review/DEV_REVIEW.json"
    frozen = load_packet(path, pin)
    app = application(frozen, pin)

    def call(method, fields, host="127.0.0.1:8766"):
        raw = urlencode(fields).encode()
        statuses = []
        output = b"".join(app({"REQUEST_METHOD": method, "PATH_INFO": "/", "HTTP_HOST": host,
                               "CONTENT_LENGTH": str(len(raw)), "wsgi.input": BytesIO(raw)},
                              lambda status, headers: statuses.append(status)))
        return statuses[0], output.decode()

    status, page = call("GET", {})
    assert status.startswith("200") and 'dir="rtl"' in page and "prior_gold" not in page
    assert call("GET", {}, "other.test")[0].startswith("403")
    assert call("POST", {"reviewer": "fixture"})[0].startswith("400")
    fields = {"reviewer": "contract fixture only"}
    for case in frozen["cases"]:
        key = case["id"]
        fields[f"{key}:status"] = "unresolved"
        fields[f"{key}:note"] = "fixture exercise"
        fields.update({f"{key}:{item['handle']}": "0" for item in case["candidates"]})
    status, response = call("POST", fields)
    assert status.startswith("200")
    assert validate_review(frozen, json.loads(response), pin)["packet_sha256"] == pin
    try:
        load_packet(path, "0" * 64)
    except ValueError:
        pass
    else:
        raise AssertionError("incorrect pin was accepted")
    print(json.dumps({"exit": 0, "packet_sha256": pin, "cases": len(frozen["cases"]),
                      "rtl": True, "incomplete_rejected": True, "json_export": True,
                      "human_reviews_received": 0, "fixture_not_counted": True}, indent=2))


if __name__ == "__main__":
    main()
