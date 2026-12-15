"""Real packaged Factory HTTP: synthetic documents, E5, pinned GGUF, history.

This is a product smoke, not a held-out scientific benchmark. Network isolation
is established by the calling environment, not claimed by this script.
"""
import argparse
from hashlib import file_digest
import json
import os
from pathlib import Path
import re
import select
import signal
import subprocess
import sys
from tempfile import TemporaryDirectory
from statistics import median, quantiles
from time import monotonic, sleep
from urllib.parse import urlencode
from urllib.request import Request, build_opener, ProxyHandler
from urllib.error import HTTPError

from smoke_core import ROOT, verify_sources

QUESTION = "جرم نمونه خیالی آذر چند گرم است؟"
TEXT = "جرم نمونه خیالی آذر برابر ۱۲٫۵ گرم است."


def latency_summary(turns):
    result={}
    for status in ("answered","no_evidence"):
        values=[row["seconds"] for row in turns if row["status"]==status]
        if values:
            result[status]={"count":len(values),"first_seconds":values[0],
                            "subsequent_p50_seconds":median(values[1:]) if len(values)>1 else None,
                            "p50_seconds":median(values),
                            "p95_seconds":quantiles(values,n=100,method="inclusive")[94] if len(values)>1 else None,
                            "max_seconds":max(values)}
    return result


def run(e5, gguf, repeats=1):
    if type(repeats) is not int or not 1<=repeats<=10:
        raise ValueError("repeats must be between 1 and 10")
    verify_sources()
    started = monotonic()
    env = dict(os.environ, HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1",
               ARVAN_GATEWAY_API_KEY="", LOCAL_RAG_PILOT_PRESSURE="1")
    for key in list(env):
        if key.startswith("LOCAL_RAG_ARVAN_") or key.lower() in ("http_proxy", "https_proxy", "all_proxy", "hf_token", "pythonpath"):
            env.pop(key, None)
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        with (root/"stderr.txt").open("w+b") as errors:
            proc = subprocess.Popen([sys.executable, "-B", str(ROOT/"owner_pilot.py"),
                         "factory", "--workspace", str(root/"factory"),
                         "--e5", str(e5), "--gguf", str(gguf), "--port", "0"],
                         cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=errors)
            try:
                assert select.select([proc.stdout], [], [], 40)[0], "CLI startup timeout"
                url = proc.stdout.readline().decode().strip().rstrip("/")
                assert re.fullmatch(r"http://127\.0\.0\.1:\d+", url), "non-loopback CLI address"
                opener = build_opener(ProxyHandler({}))
                def request(path, data=None, headers=None):
                    try:
                        with opener.open(Request(url+path, data=data, headers=headers or {}), timeout=120) as response:
                            return response.read()
                    except HTTPError as exc:
                        # Synthetic fixtures only. Preserve the server error code.
                        detail = json.loads(exc.read()) if path.startswith("/factory/api/") else {}
                        raise RuntimeError(f"{path}: HTTP {exc.code}: {detail.get('error', 'non_factory_response')}") from exc
                page = request("/").decode()
                token = re.search(r'name="factory-token" content="([^"]+)"', page)[1]
                def api(path, body=None, raw=None):
                    data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
                    return json.loads(request("/factory/api/"+path, data, {"X-Factory": token} if data is not None else {}))
                def wait(ident, expected):
                    deadline = monotonic()+120
                    while monotonic()<deadline:
                        row = api("jobs/"+ident)
                        if row["phase"] == expected:
                            return row
                        if row["phase"] in ("failed", "cancelled", "interrupted"):
                            raise RuntimeError(f"Factory job {row['phase']}: {row.get('error')}")
                        sleep(.2)
                    raise TimeoutError("Factory job timeout")
                state = api("state")
                assert state["generation_configured"] and state["index_configured"] and not state["gemini"] and not state["model_loaded"]
                api("corpora", {"id":"fixture", "label":"Public synthetic fixture"})
                job = api("jobs", {"corpus":"fixture"})["id"]
                api(f"jobs/{job}/files?name=mass.txt", raw=TEXT.encode())
                api(f"jobs/{job}/files?name=garden.txt", raw="باغ خیالی در فصل بهار شکوفه می‌دهد.".encode())
                api(f"jobs/{job}/start", {})
                converted = wait(job, "converted")
                assert len(converted["documents"]) == 2, converted
                assert not api("state")["model_loaded"]
                for ident in converted["documents"]:
                    doc = api("docs/"+ident)["document"]
                    approved = api(f"docs/{ident}/review", {"revision":doc["revision"], "reviewer":"CI fixture",
                        "note":"Synthetic smoke only, not independent review", "approve":True})
                    assert approved["approved"], approved
                t = monotonic()
                # A conversion may publish its final phase before the worker exits
                # its resource context. Retry only the explicit pre-create busy rejection.
                deadline = monotonic()+10
                while True:
                    try:
                        index = api("build", {"corpus":"fixture", "mode":"replace",
                                             "selection":converted["documents"], "expected":None})["id"]
                        break
                    except RuntimeError as exc:
                        if not str(exc).endswith("HTTP 400: factory_busy") or monotonic()>=deadline:
                            raise
                        sleep(.2)
                draft = wait(index, "staged")["draft"]
                stage_seconds = monotonic()-t
                assert api("state")["model_loaded"]
                version_token = re.search(r'name="token" value="([^"]+)"', request("/versions").decode())[1]
                form = urlencode({"token":version_token, "id":draft["id"], "expected":"", "operation":"confirm"}).encode()
                request("/versions", form, {"Content-Type":"application/x-www-form-urlencoded"})
                assert json.loads(request("/api/v1/active"))["active"] == [{"corpus_id":"fixture","active_id":draft["id"]}]
                hits = {}
                for mode in ("sparse", "dense", "hybrid"):
                    t = monotonic()
                    result = api("evidence", {"corpus":"fixture", "question":QUESTION, "mode":mode, "top_k":2})
                    assert result["version_id"] == draft["id"] and result["hits"][0]["evidence"]["source"] == "mass.txt"
                    hits[mode] = {"first_source":result["hits"][0]["evidence"]["source"], "seconds":monotonic()-t}
                chat_token = re.search(r'name="token" value="([^"]+)"', request("/chat?corpus=fixture").decode())[1]
                turns = []
                for question in (QUESTION, "zzzznomatch") * repeats:
                    t = monotonic()
                    result = json.loads(request("/api/v1/chat", json.dumps({
                        "token":chat_token,"corpus":"fixture","q":question}).encode(),
                        {"Content-Type":"application/json"}))
                    assert result["error"] is None
                    turn, = result["turns"]
                    assert turn["version_id"] == draft["id"]
                    answer = turn["result"]
                    if question == QUESTION:
                        assert answer["status"] == "answered"
                        assert any("۱۲٫۵ گرم" in c["quote"] and c["source"]=="mass.txt"
                                   for claim in answer["claims"] for c in claim["citations"])
                    else:
                        assert answer["status"] == "no_evidence" and not answer["claims"]
                    turns.append({"status":answer["status"], "seconds":monotonic()-t, "model":answer["model"]})
                history = json.loads(request("/api/v1/chat?corpus=fixture"))
                assert [t["result"]["status"] for t in history["turns"]] == ["answered", "no_evidence"] * repeats
                return {"fixture_members":draft["members"],"version_id":draft["id"],"retrieval":hits,
                        "stage_seconds":stage_seconds,"turns":turns,"history_count":len(history["turns"]),
                        "repeats":repeats,"latency":latency_summary(turns),
                        "elapsed_seconds":monotonic()-started,"actual_e5_gguf":True,"external_generation":False}
            finally:
                if proc.poll() is None:
                    proc.send_signal(signal.SIGINT)
                try:
                    proc.communicate(timeout=20)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.communicate()
                    raise
                if proc.returncode != 0:
                    errors.seek(0)
                    print(errors.read().decode(errors="replace")[-4000:], file=sys.stderr)
                    raise RuntimeError(f"Factory exit {proc.returncode}")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--e5", type=Path, required=True)
    p.add_argument("--gguf", type=Path, required=True)
    p.add_argument("--receipt", type=Path, required=True)
    p.add_argument("--repeats",type=int,default=1)
    a = p.parse_args()
    report = run(a.e5.resolve(), a.gguf.resolve(),a.repeats)
    a.receipt.write_text(json.dumps(report, ensure_ascii=False, indent=2))
    print(json.dumps(report, ensure_ascii=False))
