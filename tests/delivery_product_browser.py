"""Delivery journey over two real, owner-authorized public project documents.

No authored document fixtures, simulated encoder, simulated generator or review
of unreadable PDFs. Automation approves only byte-identical native Markdown
after exact original/block verification. This is technical, not independent
human/scientific acceptance.
"""
import argparse
from contextlib import contextmanager, closing
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import select
import signal
import sqlite3
import subprocess
from time import monotonic
from zipfile import ZipFile

from playwright.sync_api import sync_playwright, expect
from check_q06_offline_install import prove_isolation

ROOT = Path(__file__).resolve().parents[1]
PINS = {
    "QUICKSTART_FA.md": ("d90774ef1bb621a3ff8b5f63b11c4ef95acbf206",
                         "fe3f79049656c4abf674752857534ddacec6c3d9db3cadd51b0d475e7c65a935", 7052),
    "REVIEWER_FA.md": ("dd99e2425a6eff0d823a69ed93a7ac2bc1fd1fd2",
                      "0301664c6871a4964aeac7d8db2f5e00e1c3c260077dfee82bcfa7aca0b7a83b", 3861),
}
PROVENANCE = "Shahbazi-Amir/local_rag@28f8a05c7aa06cdda5d86660998d9566bf6aa720"
CORPUS = "delivery-docs"
CASES = (
    ("review_port", "نشانی فرم داوری مستقل LR-01 چیست؟", "REVIEWER_FA.md", "127.0.0.1:8766/"),
    ("mac_lock", "نسخهٔ llama-cpp-python برای نصب کامل Intel Mac در lock چند است؟",
     "QUICKSTART_FA.md", "۰٫۲٫۹۰"),
    ("related_unknown", "شماره تلفن پشتیبانی داوری مستقل LR-01 چیست؟", None, None),
    ("unrelated_unknown", "پایتخت برزیل چیست؟", None, None),
)


def digest(raw):
    return sha256(raw).hexdigest()


def verify_input(root):
    import hashlib
    originals = {}
    for name, (blob, pin, size) in PINS.items():
        raw = (root / "packaging" / name).read_bytes()
        assert (len(raw), digest(raw), hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()) == (
            size, pin, blob), name
        originals[name] = raw
    for _, _, source, answer in CASES:
        if source:
            assert answer in originals[source].decode(), source
    return originals


def check_native(detail, raw):
    doc, side, md = detail["document"], detail["sidecar"], detail["markdown"]
    assert doc["source"]["sha256"] == digest(raw) and md.encode() == raw
    assert side["markdown_sha256"] == digest(raw), "converted Markdown hash mismatch"
    assert not side["warnings"] and not side.get("pages_without_text"), "unresolved warnings"
    for block in side["blocks"]:
        start, end = block["markdown_range"]
        assert 0 <= start < end <= len(md) and md[start:end] == block["text"]
    assert side["blocks"]
    return len(side["blocks"])


def check_citation(citation, originals):
    name = citation["source"]
    md = originals[name].decode()
    start, end = citation["start"], citation["end"]
    return (0 <= start < end <= len(md) and md[start:end] == citation["quote"])


def assess(turn, source, answer, originals):
    result = turn["result"]
    claims = result["claims"]
    cites = [c for claim in claims for c in claim["citations"]]
    faithful = all(check_citation(c, originals) for c in cites)
    if source:
        match = (result["status"] == "answered" and bool(cites)
                 and any(c["source"] == source and answer in c["quote"] for c in cites)
                 and any(answer in claim["text"] for claim in claims)
                 and all(c["source"] == source and answer in c["quote"] for c in cites))
    else:
        match = result["status"] == "no_evidence" and not claims and not cites
    return {"status": result["status"], "backend": result["backend"], "model": result["model"],
            "mode": result["mode"], "citation_count": len(cites), "exact_offsets": faithful,
            "expected_answer_or_abstention": bool(match), "citation_sources": sorted({c["source"] for c in cites})}


def history(db):
    with closing(sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True)) as conn:
        return [json.loads(row[0]) for row in conn.execute(
            "SELECT receipt FROM chat_history_v1 WHERE corpus=? ORDER BY seq", (CORPUS,))]


@contextmanager
def serve(work, product, python, e5, gguf):
    env = dict(os.environ, HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", ARVAN_GATEWAY_API_KEY="",
               NO_PROXY="127.0.0.1,localhost", OMP_NUM_THREADS="2", MKL_NUM_THREADS="2",
               OPENBLAS_NUM_THREADS="2", LOCAL_RAG_PILOT_PRESSURE="1")
    for key in list(env):
        if key.startswith("LOCAL_RAG_ARVAN_") or key.lower() in (
                "http_proxy", "https_proxy", "all_proxy", "pythonpath", "hf_token"):
            env.pop(key)
    with (work / "factory-stderr.log").open("ab") as errors:
        proc = subprocess.Popen([str(python), "-B", str(product / "owner_pilot.py"), "factory",
            "--workspace", str(work / "workspace"), "--e5", str(e5), "--gguf", str(gguf), "--port", "0"],
            cwd=product, env=env, stdout=subprocess.PIPE, stderr=errors)
        try:
            assert select.select([proc.stdout], [], [], 40)[0], "CLI startup timeout"
            url = proc.stdout.readline().decode().strip().rstrip("/")
            assert re.fullmatch(r"http://127\.0\.0\.1:\d+", url), "CLI did not expose a loopback address"
            yield url
        finally:
            if proc.poll() is None:
                proc.send_signal(signal.SIGINT)
            try:
                proc.communicate(timeout=30)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.communicate()
                raise
            assert proc.returncode == 0, f"Factory exit {proc.returncode}"


def run(work, host_namespace, product, python):
    start = monotonic()
    report = {"scope": "installed Linux CPU real-browser/public project Markdown, not independent scientific acceptance",
              "source_revision": PROVENANCE, "inputs": {
                  name: {"blob": p[0], "sha256": p[1], "bytes": p[2]} for name, p in PINS.items()},
              "new_api_dispatches": 0, "api": "NOT_RUN_no_approved_policy_key_shared_ledger",
              "cases": [], "steps": {}, "status": "in_progress"}
    receipt = work / "delivery.json"

    def record(step, value):
        report["steps"][step] = value
        receipt.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
        print("DELIVERY_STEP", step, json.dumps(value, ensure_ascii=False), flush=True)

    try:
        report["isolation"] = prove_isolation(host_namespace)
        originals = verify_input(ROOT)
        # Recheck source-only package manifest before launching installed code.
        archive = work / "full-source.zip"
        manifest = json.loads((product / "SOURCE_SHA256.json").read_text())
        assert all(digest((product / name).read_bytes()) == pin for name, pin in manifest.items())
        report["package"] = {"bytes": archive.stat().st_size, "sha256": digest(archive.read_bytes()),
                             "source_files": len(manifest)}
        settings = json.loads((product / "packaging/model-manifest.json").read_text())["models"]
        e5 = work / "model" / settings["e5"]["revision"]
        gguf = work / "qwen" / settings["qwen"]["filename"]
        record("installed_package", report["package"])
        db = work / "workspace/registry.sqlite3"
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            with serve(work, product, python, e5, gguf) as url:
                page = browser.new_page(viewport={"width": 1280, "height": 900}, accept_downloads=True)
                page.set_default_timeout(120000)
                errors = []
                page.on("pageerror", lambda exc: errors.append(type(exc).__name__))
                page.goto(url + "/factory/corpora")
                expect(page.locator("html")).to_have_attribute("dir", "rtl")
                state = page.request.get(url + "/factory/api/state").json()
                assert state["index_configured"] and state["generation_configured"] and not state["gemini"] and not state["model_loaded"]
                page.locator("#corpus-id").fill(CORPUS)
                page.locator("#corpus-label").fill("راهنماهای واقعی و عمومی Local RAG")
                page.get_by_role("button", name="ایجاد پیکره").click()
                page.wait_for_url("**/factory/upload?corpus=" + CORPUS)
                page.locator("#sources").set_input_files([ROOT / "packaging" / n for n in originals])
                page.get_by_role("button", name="شروع تبدیل", exact=True).click()
                expect(page.get_by_text("آمادهٔ بازبینی", exact=True)).to_be_visible(timeout=90000)
                state = page.request.get(url + "/factory/api/state").json()
                assert not state["model_loaded"] and len(state["documents"]) == 2
                docs = {d["source"]["name"]: d for d in state["documents"]}
                assert set(docs) == set(originals) and not db.exists()
                counts = {}
                for name, doc in docs.items():
                    path = url + "/factory/api/docs/" + doc["id"]
                    detail = page.request.get(path).json()
                    original = page.request.get(path + "/original")
                    assert original.status == 200 and original.body() == originals[name]
                    counts[name] = check_native(detail, originals[name])
                record("native_conversion", {"documents": len(docs), "blocks": counts, "original_bytes_match": True})
                token = page.locator('meta[name="factory-token"]').get_attribute("content")
                denied = page.request.post(url + "/factory/api/build", headers={"X-Factory": token},
                    data={"corpus": CORPUS, "mode": "replace", "selection": [d["id"] for d in docs.values()], "expected": None})
                assert denied.status == 400 and denied.json()["error"] == "document_not_approved"
                record("unapproved_build_guard", "PASS")
                for name, doc in docs.items():
                    page.goto(url + "/factory/review?doc=" + doc["id"])
                    expect(page.get_by_role("heading", name="پیش‌نمایش Markdown")).to_be_visible()
                    with page.expect_download() as downloaded:
                        page.get_by_role("link", name="دانلود Markdown").click()
                    assert downloaded.value.path().read_bytes() == originals[name]
                    page.locator("#reviewer").fill("Automated byte-integrity review")
                    page.locator("#review-note").fill("Byte-identical native Markdown and exact block offsets compared with authorized repository original; not human review.")
                    page.get_by_role("button", name="تأیید تبدیل").click()
                    expect(page.get_by_text("تأییدشده", exact=True)).to_be_visible()
                record("review", "two byte-identical native Markdown originals approved by automated integrity comparison")
                page.goto(url + "/factory/build?corpus=" + CORPUS)
                page.locator("#membership-mode").select_option("replace")
                for checkbox in page.locator("#available-docs input[type=checkbox]").all():
                    checkbox.check()
                begin = monotonic()
                page.locator("#build-submit").click()
                expect(page.locator(".job .tag")).to_have_text("پیش‌نویس ثبت شد", timeout=240000)
                state = page.request.get(url + "/factory/api/state").json()
                job, = [j for j in state["jobs"] if j["kind"] == "index" and j["corpus"] == CORPUS]
                draft = job["draft"]
                assert state["model_loaded"] and len(job["membership"]) == 2 and draft["members"] >= 2
                active = page.request.get(url + "/api/v1/active").json()["active"]
                assert not active
                record("real_e5_stage", {"seconds": monotonic()-begin, "version": draft["id"], "documents": len(job["membership"]), "chunks": draft["members"]})
                page.goto(url + "/versions")
                page.locator("tr").filter(has=page.locator(f'code[title="{draft["id"]}"]')).get_by_role(
                    "button", name="فعال‌سازی آزمایشی").click()
                expect(page.get_by_role("status")).to_contain_text("نسخهٔ فعال پایلوت تغییر کرد")
                active = page.request.get(url + "/api/v1/active").json()["active"]
                assert active == [{"corpus_id": CORPUS, "active_id": draft["id"]}]
                record("confirm", {"active": draft["id"], "previous_active": None})
                hits = []
                for key, question, source, answer in CASES[:2]:
                    for mode in (("dense", "hybrid") if key == "review_port" else ("hybrid",)):
                        page.goto(url + "/factory/evidence?corpus=" + CORPUS)
                        page.locator("#evidence-mode").select_option(mode)
                        page.locator("#evidence-limit").select_option("5")
                        page.locator("#evidence-question").fill(question)
                        begin = monotonic()
                        with page.expect_response(lambda r:r.url.endswith("/api/evidence")) as response:
                            page.get_by_role("button", name="جست‌وجوی شواهد").click()
                        result = response.value.json()
                        assert response.value.status == 200 and result["version_id"] == draft["id"]
                        assert result["encoder_revision"] == settings["e5"]["revision"]
                        witnesses = [h["evidence"] for h in result["hits"]]
                        assert witnesses and all(check_citation(c, originals) for c in witnesses)
                        matches = [i+1 for i,c in enumerate(witnesses) if c["source"] == source and answer in c["quote"]]
                        hits.append({"case": key, "mode": mode, "first_expected_rank": matches[0] if matches else None,
                                     "hits": len(witnesses), "exact_offsets": True, "seconds": monotonic()-begin})
                        expect(page.locator(".evidence-hit").first).to_be_visible()
                        page.get_by_role("link", name="بررسی منشأ همین شاهد").first.click()
                        expect(page.get_by_role("heading", name="منشأ شاهد در نسخهٔ فعال")).to_be_visible()
                        assert page.locator("pre mark").text_content() == witnesses[0]["quote"]
                record("real_e5_visible_evidence", hits)
                for key, question, source, answer in CASES:
                    page.goto(url + "/chat?corpus=" + CORPUS)
                    page.locator('textarea[name="q"]').fill(question)
                    begin = monotonic()
                    page.get_by_role("button", name="ارسال", exact=True).click(timeout=120000)
                    expect(page.get_by_role("heading", name=question, exact=True)).to_be_visible(timeout=120000)
                    stored = history(db)
                    assert len(stored) == len(report["cases"]) + 1 and stored[-1]["version_id"] == draft["id"]
                    assert stored[-1]["question"] == question
                    metric = assess(stored[-1], source, answer, originals)
                    assert metric["backend"] == "local" and metric["exact_offsets"]
                    row = {"case": key, "expected": "answered" if source else "no_evidence", "seconds": monotonic()-begin, **metric}
                    report["cases"].append(row)
                    record("chat_cases_completed", len(report["cases"]))
                    print("DELIVERY_CASE", json.dumps(row, ensure_ascii=False), flush=True)
                    if metric["citation_count"]:
                        article = page.locator("article").filter(has=page.get_by_role("heading", name=question, exact=True))
                        article.get_by_role("link", name="بررسی منشأ همین شاهد").first.click()
                        expect(page.get_by_role("heading", name="منشأ شاهد در نسخهٔ فعال")).to_be_visible()
                        assert page.locator("pre mark").count() == 1
                before = history(db)
                page.goto(url + "/chat?corpus=" + CORPUS)
                expect(page.locator("article")).to_have_count(len(CASES))
                page.screenshot(path=work / "chat-public-docs.png", full_page=True)
                assert not errors, errors
                page.close()
            with serve(work, product, python, e5, gguf) as reopened:
                page = browser.new_page()
                page.goto(reopened + "/chat?corpus=" + CORPUS)
                expect(page.locator("article")).to_have_count(len(CASES))
                assert history(db) == before
                assert page.request.get(reopened + "/api/v1/active").json()["active"] == active
                assert not page.request.get(reopened + "/factory/api/state").json()["model_loaded"]
                record("cold_reopen", {"history": len(before), "same_active_version": True, "model_lazy": True})
                page.close()
            browser.close()
        report["status"] = "COMPLETE"
        report["answer_checks_passed"] = sum(x["expected_answer_or_abstention"] for x in report["cases"])
        report["answer_checks_total"] = len(CASES)
        report["quality"] = "diagnostic_pass" if report["answer_checks_passed"] == len(CASES) else "FAIL"
    except BaseException as exc:
        report.update(status="FAILED", failure_type=type(exc).__name__, failure=str(exc)[:1200])
        raise
    finally:
        report["elapsed_seconds"] = monotonic()-start
        receipt.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
        print("DELIVERY_RESULT", json.dumps(report, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--product", type=Path, required=True)
    parser.add_argument("--python", type=Path, required=True)
    parser.add_argument("--host-namespace", required=True)
    args = parser.parse_args()
    run(args.work, args.host_namespace, args.product, args.python)
