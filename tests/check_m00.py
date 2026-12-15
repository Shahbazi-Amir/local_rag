"""Run inside the macOS deny-network sandbox described in README.md."""

import argparse
import errno
import hashlib
import json
from pathlib import Path
import socket
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from light_runtime import run_experiment
CASES = (
    ("کتابخانهٔ خیالی سرو چه روز و ساعتی باز می‌شود؟", "library.txt", 1),
    ("آیا ورود به باغ نارون رایگان است؟", "garden.txt", 2),
    ("ارتفاع قلهٔ دماوند چند متر است؟", None, None),
    ("آیا باغ نارون پارکینگ دارد؟", None, None),
)


def verify_citation(result, source, line):
    assert result["status"] == "answered", result
    assert len(result["citations"]) == 1, result
    citation, = result["citations"]
    assert (citation["source"], citation["line"]) == (source, line), result
    raw = (ROOT / "fixtures" / "m00" / source).read_bytes()
    text = raw.decode("utf-8")
    start, end = citation["start"], citation["end"]
    assert 0 <= start < end <= len(text), citation
    assert citation["source_sha256"] == hashlib.sha256(raw).hexdigest(), citation
    assert text.count("\n", 0, start) + 1 == line, citation
    assert result["answer"] == text[start:end] == text.splitlines()[line - 1], result
    assert citation["chunk_id"] in {hit["id"] for hit in result["hits"]}, result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--e5", type=Path, required=True)
    parser.add_argument("--gguf", type=Path, required=True)
    args = parser.parse_args()
    with socket.socket() as sock:
        assert sock.connect_ex(("127.0.0.1", 9)) in (errno.EPERM, errno.EACCES), (
            "network policy missing: even loopback must be denied"
        )

    command = [
        "/usr/bin/time", "-lp", sys.executable, "-B", str(ROOT / "local_rag.py"),
        "--e5", str(args.e5.resolve()), "--gguf", str(args.gguf.resolve()),
    ]
    for question, _, _ in CASES:
        command.extend(("--question", question))
    command.extend(str(p) for p in sorted((ROOT / "fixtures" / "m00").glob("*.txt")))

    runs = []
    for _ in range(2):
        run = subprocess.run(command, cwd=ROOT, capture_output=True, check=True)
        results = json.loads(run.stdout)
        for result, (question, source, line) in zip(results, CASES, strict=True):
            assert result["question"] == question, result
            if source is None:
                assert result["status"] == "no_evidence", result
                assert result["answer"] is None and result["citations"] == [], result
            else:
                verify_citation(result, source, line)
        runs.append((run.stdout, run.stderr.decode()))

    assert runs[0][0] == runs[1][0], "independent runs produced different JSON bytes"
    print(json.dumps({
        "network": "denied by OS profile, loopback rejection verified",
        "runs": [
            {
                "output_sha256": hashlib.sha256(output).hexdigest(),
                "time_output": timing.splitlines(),
            }
            for output, timing in runs
        ],
        "results": json.loads(runs[0][0]),
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    raise SystemExit(run_experiment(main))
