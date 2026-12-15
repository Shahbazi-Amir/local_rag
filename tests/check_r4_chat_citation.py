"""Verify the citation and POST contract with deterministic extractive generation."""
from contextlib import closing
from io import BytesIO
import json
from pathlib import Path
import re
import sqlite3
import sys
from tempfile import TemporaryDirectory
from wsgiref.util import setup_testing_defaults

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from generation import Claim, GenerationResult
from registry_api import application


def main():
    def fixture_generator(question, hits, _version):
        quote = next(chunk for chunk, _ in hits if chunk.source == "revised.txt")
        return GenerationResult("fixture", "contract", "answered", (Claim(quote.quote, (quote,)),),
                                "extractive")

    with TemporaryDirectory() as work:
        db = Path(work) / "chat.sqlite3"
        source = ROOT / ".m00-runtime/r3-036/registry.sqlite3"
        with closing(sqlite3.connect(source.resolve().as_uri() + "?mode=ro", uri=True)) as src:
            with closing(sqlite3.connect(db)) as dst:
                src.backup(dst)
        app = application(db, fixture_generator)

        def request(path, method="GET", data=None):
            body = json.dumps(data or {}, ensure_ascii=False).encode()
            env, statuses = {}, []
            setup_testing_defaults(env)
            env.update(PATH_INFO=path, REQUEST_METHOD=method, HTTP_HOST="127.0.0.1",
                       CONTENT_LENGTH=str(len(body)))
            env["wsgi.input"] = BytesIO(body)
            output = b"".join(app(env, lambda status, headers: statuses.append(status)))
            return statuses[0], output.decode()

        _, home = request("/chat")
        token = re.search(r'name="token" value="([^"]+)"', home)[1]
        bad, _ = request("/api/v1/chat", "POST", {"corpus": "lifecycle-dev", "q": "کتابخانه"})
        assert bad.startswith("403")
        ok, body = request("/api/v1/chat", "POST", {
            "corpus": "lifecycle-dev", "q": "کتابخانه", "token": token,
        })
        result = json.loads(body)["turns"][0]
        citation = result["result"]["claims"][0]["citations"][0]
        assert ok.startswith("200") and citation["quote"] == "ساعت کتابخانه نه است."
        assert citation["start"] == 0 and citation["end"] == len(citation["quote"])
        print(json.dumps({"exit": 0, "generation": "fixture", "csrf_rejected": True,
                          "citation": citation, "version_id": result["version_id"]},
                         ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
