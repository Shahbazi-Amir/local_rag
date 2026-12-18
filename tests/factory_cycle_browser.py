"""Real browser + real conversion/registry/index persistence; fake encoder/generator only."""
from contextlib import contextmanager
import re
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Thread
from wsgiref.simple_server import make_server
from zipfile import ZipFile
import os

import numpy as np
import pymupdf
from playwright.sync_api import sync_playwright, expect

from factory_http import FactoryServer, factory_application
from factory_jobs import FactoryJobs
from generation import Claim, GenerationResult
from knowledge_chat import chat_history
from knowledge_versions import active_versions
from owner_pilot import version_handler
from registry_api import LocalRequestHandler, application, local_http_boundary
from test_factory_page_repair import make_digit_risk_pdf

TEXT = "جرم آزمایش ۱۲ کیلوگرم است."


class FixtureEncoder:
    """Synthetic vectors test storage and dispatch, never retrieval/model quality."""
    max_seq_length = 512

    def tokenizer(self, text, **_):
        return {"input_ids": list(range(len(text.split()) + 2))}

    def encode(self, inputs, **_):
        values = np.zeros((len(inputs), 384), dtype=np.float32)
        values[:, 0] = 1
        return values


def main():
    out = Path(os.environ.get("FACTORY_BROWSER_RECEIPTS", "factory-browser-receipts"))
    out.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory() as temp:
        base = Path(temp)
        db = base / "registry.sqlite3"
        archive = base / "paper.zip"
        with ZipFile(archive, "w") as z:
            z.writestr("paper.md", TEXT + "\n")
        pdf = base / "table.pdf"
        with pymupdf.open() as doc:
            doc.new_page().insert_text((72, 72), "Fixture measurement: 42 kg")
            doc.save(pdf)
        mixed=base/"mixed.pdf"
        with pymupdf.open() as mixed_doc,pymupdf.open() as raster:
            mixed_doc.new_page().insert_text((40,60),"Native measurement: 42 kg")
            source=raster.new_page()
            source.insert_text((40,60),"Missing scanned measurement: 999 kg")
            page_image=mixed_doc.new_page()
            page_image.insert_image(page_image.rect,pixmap=source.get_pixmap())
            assert not page_image.get_text().strip()
            mixed_doc.save(mixed)
        digit_pdf=base/"digit-risk.pdf"
        make_digit_risk_pdf(digit_pdf)
        release = Event()
        entered = Event()
        loads, calls, rerank_loads = [], [], []

        @contextmanager
        def work():
            # A bounded barrier makes cancellation deterministic without replacing
            # the HTTP path, worker, parser, database, or retry implementation.
            if not entered.is_set():
                entered.set()
                if not release.wait(25):
                    raise RuntimeError("fixture_barrier_timeout")
            yield

        def load():
            loads.append(1)
            return FixtureEncoder()

        def generate(question, hits, version):
            calls.append((question, version))
            match = next((c for c, _ in hits if TEXT in c.quote), None)
            return GenerationResult("fixture", "fixture-only", "answered" if match else "no_evidence",
                                    (Claim(TEXT, (match,)),) if match else (), "extractive")

        def load_reranker(path):
            rerank_loads.append(path.name)
            return lambda pairs: [float(TEXT in p) for _, p in pairs]

        service = FactoryJobs(base / "factory", db, e5=base / "fixture-encoder", work=work, loader=load,
                              reranker=base / "fixture-reranker", reranker_loader=load_reranker)
        versions = version_handler(db, {}, before_move=service.activation_guard, allow_retirement=True)
        app = factory_application(service, application(db, generate, versions=versions, witness_links=True), generate)
        with make_server("127.0.0.1", 0, local_http_boundary(app), server_class=FactoryServer,
                         handler_class=LocalRequestHandler) as server:
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            url = f"http://127.0.0.1:{server.server_port}"
            try:
                with sync_playwright() as pw:
                    browser = pw.chromium.launch()
                    page = browser.new_page(viewport={"width": 1280, "height": 900})
                    page.set_default_timeout(20000)
                    errors = []
                    page.on("pageerror", lambda exc: errors.append(str(exc)))
                    page.goto(url + "/versions")
                    expect(page.get_by_role("heading", name="نسخه‌های پایلوت")).to_be_visible()
                    assert not db.exists()
                    page.goto(url + "/factory/corpora")
                    page.locator("#corpus-id").fill("fixture")
                    page.locator("#corpus-label").fill("آزمایش چرخه")
                    page.get_by_role("button", name="ایجاد پیکره").click()
                    page.wait_for_url("**/factory/upload?corpus=fixture")
                    page.locator("#sources").set_input_files([archive, pdf])
                    page.get_by_role("button", name="شروع تبدیل", exact=True).click()
                    cancel = page.get_by_role("button", name="لغو پردازش")
                    expect(cancel).to_be_visible()
                    assert entered.is_set()
                    with page.expect_response(lambda response: response.url.endswith("/cancel")) as cancelled:
                        cancel.click()
                    assert cancelled.value.status == 202
                    release.set()
                    expect(page.get_by_text("لغوشده", exact=True)).to_be_visible()
                    assert not service.documents() and not db.exists() and not loads
                    page.reload()
                    page.get_by_role("button", name="ادامه با دادهٔ موجود").click()
                    expect(page.get_by_text("آمادهٔ بازبینی", exact=True)).to_be_visible(timeout=60000)
                    state = page.request.get(url + "/factory/api/state").json()
                    assert len(state["documents"]) == 2 and len(state["jobs"]) == 1
                    assert not db.exists() and not loads and not calls and not state["gemini"]
                    token = page.locator('meta[name="factory-token"]').get_attribute("content")
                    invalid = page.request.post(url + "/factory/api/build",
                        headers={"X-Factory": token}, data={"corpus": "fixture", "mode": "replace",
                        "expected": None, "selection": [state["documents"][0]["id"]]})
                    assert invalid.status == 400 and invalid.json()["error"] == "document_not_approved"
                    for doc in state["documents"]:
                        page.goto(url + "/factory/review?doc=" + doc["id"])
                        page.locator("#reviewer").fill("Fixture review")
                        page.locator("#review-note").fill("Synthetic original compared; not human/product acceptance.")
                        if doc["source"]["name"] == "table.pdf":
                            endpoint = url + "/factory/api/docs/" + doc["id"]
                            original = page.request.get(endpoint).json()
                            block, = original["sidecar"]["blocks"]
                            page.locator("#located-editor summary").click()
                            page.locator("#located-target").select_option(block["id"])
                            page.locator("#located-text").fill("Fixture corrected measurement: 43 kg")
                            with page.expect_response(lambda response: response.url.endswith("/review")) as denied:
                                page.get_by_role("button", name="ثبت اصلاح موضعی").click()
                            assert denied.value.status == 400
                            assert denied.value.json()["error"] == "numeric_change_confirmation_required"
                            assert page.request.get(endpoint).json()["document"]["revision"] == 0
                            page.locator("#confirm-numbers").check()
                            with page.expect_response(lambda response: response.url.endswith("/review")) as saved:
                                page.get_by_role("button", name="ثبت اصلاح موضعی").click()
                            assert saved.value.status == 200
                            expect(page.get_by_role("heading", name="تغییر عدد ثبت‌شده")).to_be_visible()
                            corrected = page.request.get(endpoint).json()
                            corrected_block, = corrected["sidecar"]["blocks"]
                            assert corrected["document"]["revision"] == 1 and not corrected["document"]["approved"]
                            assert corrected_block["bbox"] == block["bbox"]
                            assert corrected_block["source_text"] == block["text"]
                            assert corrected["sidecar"]["parent_sidecar_sha256"] == original["document"]["sidecar_sha256"]
                            lo, hi = corrected_block["revision_range"]
                            assert corrected["markdown"][lo:hi] == corrected_block["text"]
                            page.locator("#reviewer").fill("Fixture review")
                            page.locator("#review-note").fill("Synthetic correction path only; not scientific adjudication")
                            print("PASS: real browser located correction, numeric acknowledgement, source bbox and revision offsets", flush=True)
                        page.get_by_role("button", name="تأیید تبدیل").click()
                        expect(page.get_by_text("تأییدشده", exact=True)).to_be_visible()
                    page.get_by_role("link", name="ساخت دانش پیکره").click()
                    page.locator("#membership-mode").select_option("replace")
                    boxes = page.locator("#available-docs input[type=checkbox]")
                    expect(boxes).to_have_count(2)
                    for box in boxes.all():
                        box.check()
                    page.locator("#build-submit").click()
                    expect(page.locator(".job .tag")).to_have_text(
                        re.compile("پیش‌نویس ثبت شد|ناموفق|لغوشده|متوقف‌شده"), timeout=60000)
                    state = page.request.get(url + "/factory/api/state").json()
                    index_job = next(j for j in state["jobs"] if j["kind"] == "index")
                    print("Factory index terminal:", index_job["phase"], index_job.get("step"), index_job.get("error"), flush=True)
                    assert index_job["phase"] == "staged", index_job
                    assert loads == [1] and not calls and active_versions(db) == []
                    draft = index_job["draft"]
                    try:
                        service.activation_guard(draft["id"], "wrong-base", False)
                    except ValueError as exc:
                        assert str(exc) == "stale_active_version"
                    else:
                        raise AssertionError("stale factory draft was accepted")
                    page.screenshot(path=out / "knowledge-build.png", full_page=True)
                    page.get_by_role("link", name="رفتن به نسخه‌ها").click()
                    with page.expect_response(lambda r:r.url.endswith("/versions") and r.request.method=="POST") as activation:
                        page.get_by_role("button", name="فعال‌سازی آزمایشی").click()
                    response=activation.value
                    origin=response.request.header_value("origin")
                    fetch_site=response.request.header_value("sec-fetch-site")
                    print("Native local form:",response.status,"origin_matches",origin==url,"fetch_site",fetch_site,flush=True)
                    assert response.status==200 and origin==url and fetch_site=="same-origin"
                    expect(page.get_by_role("status")).to_contain_text("نسخهٔ فعال پایلوت تغییر کرد")
                    assert active_versions(db) == [{"corpus_id":"fixture", "active_id":draft["id"]}]
                    page.screenshot(path=out / "versions.png", full_page=True)
                    page.goto(url + "/factory/evidence?corpus=fixture")
                    page.locator("#evidence-question").fill("جرم آزمایش")
                    page.get_by_role("button", name="جست‌وجوی شواهد").click()
                    expect(page.get_by_text("شواهد بازیابی‌شده", exact=True)).to_be_visible()
                    expect(page.locator(".evidence-hit blockquote").first).to_contain_text(TEXT)
                    assert not calls
                    page.screenshot(path=out / "local-evidence.png", full_page=True)
                    located = page.request.post(url + "/factory/api/evidence",
                        headers={"X-Factory": token}, data={"corpus": "fixture", "question": "corrected measurement"}).json()
                    hit = next(h["evidence"] for h in located["hits"] if "43 kg" in h["evidence"]["quote"])
                    assert hit["part"].endswith(":review:1:located-correction")
                    assert hit["part_bbox"] == corrected_block["bbox"]
                    assert corrected["markdown"][hit["start"]:hit["end"]] == hit["quote"]
                    assert not any("42 kg" in h["evidence"]["quote"] for h in located["hits"])
                    print("PASS: active sparse snapshot cites corrected Markdown range and original PDF bbox", flush=True)
                    page.locator("#evidence-question").fill("zzzznomatch")
                    page.get_by_role("button", name="جست‌وجوی شواهد").click()
                    expect(page.get_by_text("شاهدی با تطابق واژگانی پیدا نشد.", exact=True)).to_be_visible()
                    for mode, label in (("dense", "معنایی (E5)"), ("hybrid", "ترکیبی (E5 + BM25)")):
                        page.locator("#evidence-mode").select_option(mode)
                        page.locator("#evidence-limit").select_option("3")
                        page.locator("#evidence-question").fill("جرم آزمایش")
                        with page.expect_response(lambda r: r.url.endswith("/api/evidence")) as response:
                            page.get_by_role("button", name="جست‌وجوی شواهد").click()
                        result = response.value.json()
                        assert response.value.status == 200 and result["mode"] == f"local_{mode}_retrieval"
                        assert result["encoder_revision"] == "fixture-encoder"
                        assert result["version_id"] == draft["id"] and 0 < len(result["hits"]) <= 3
                        expect(page.get_by_text("روش: " + label, exact=True)).to_be_visible()
                    for body, expected_error in [
                        ({"mode": "unknown"}, "invalid_retrieval_mode"),
                        ({"mode": "dense", "top_k": 11}, "invalid_retrieval_limit"),
                        ({"mode": "dense", "question": "x " * 511}, "embedding_query_too_long"),
                    ]:
                        response = page.request.post(url + "/factory/api/evidence",
                            headers={"X-Factory": token}, data={"corpus": "fixture",
                                "question": "جرم آزمایش", **body})
                        assert response.status == 400 and response.json()["error"] == expected_error, response.json()
                    assert not calls and loads == [1] and not rerank_loads
                    print("PASS: explicit dense/hybrid browser search, pinned version, invalid mode/limit/query rejected", flush=True)
                    page.locator("#evidence-mode").select_option("reranked")
                    with page.expect_response(lambda r: r.url.endswith("/api/evidence")) as response:
                        page.get_by_role("button", name="جست‌وجوی شواهد").click()
                    result = response.value.json()
                    assert response.value.status == 200 and result["mode"] == "local_reranked_retrieval"
                    assert result["version_id"] == draft["id"] and result["reranker_revision"] == "fixture-reranker"
                    assert result["hits"][0]["evidence"]["quote"] == TEXT
                    expect(page.get_by_text("روش: ترکیبی + بازرتبه‌بندی (mMARCO)", exact=True)).to_be_visible()
                    assert rerank_loads == ["fixture-reranker"] and not calls
                    page.screenshot(path=out / "reranked-evidence.png", full_page=True)
                    print("PASS: explicit browser reranker, lazy load, pinned version and original quote", flush=True)
                    page.goto(url + "/chat?corpus=fixture")
                    page.locator('textarea[name="q"]').fill("جرم آزمایش")
                    page.get_by_role("button", name="ارسال", exact=True).click()
                    expect(page.locator("article p").first).to_contain_text(TEXT)
                    expect(page.get_by_text("paper.zip/paper.md", exact=True)).to_be_visible()
                    page.goto(url + "/chat?corpus=fixture")
                    expect(page.locator("article p").first).to_contain_text(TEXT)
                    history = chat_history(db, "fixture")
                    assert len(history) == 1 and history[0]["version_id"] == draft["id"]
                    assert calls == [("جرم آزمایش", draft["id"])]
                    assert history[0]["result"]["backend"] == "fixture"
                    page.screenshot(path=out / "fixture-chat.png", full_page=True)
                    # The correction route for an unhelpful selected quote is local
                    # evidence search, with the original question prefilled and no
                    # implicit retrieval or remote dispatch.
                    evidence_requests = []
                    def watch_evidence(request):
                        if request.url.endswith("/api/evidence"):
                            evidence_requests.append(request.url)
                    page.on("request", watch_evidence)
                    page.get_by_role("link", name="جست‌وجوی دوبارهٔ شواهد همین پرسش").click()
                    expect(page.locator("#evidence-question")).to_have_value("جرم آزمایش")
                    assert "#q=" in page.url and "q=" not in page.url.split("#")[0]
                    assert evidence_requests == [] and calls == [("جرم آزمایش", draft["id"])]
                    page.remove_listener("request", watch_evidence)
                    page.goto(url + "/chat?corpus=fixture")
                    page.get_by_role("link",name="بررسی منشأ همین شاهد").click()
                    expect(page.get_by_role("heading",name="منشأ شاهد در نسخهٔ فعال")).to_be_visible()
                    expect(page.locator("pre mark")).to_have_text(TEXT)
                    expect(page.get_by_text("آخرین بازبینی سند: 0",exact=False)).to_be_visible()
                    witness_url=page.url
                    paper_doc=next(d for d in state["documents"] if d["source"]["name"] != "table.pdf")
                    service.review(paper_doc["id"],0,edited="متن بازبینی جدید بدون انتشار.\n",
                                   reviewer="Fixture",note="New draft only",confirm_numbers=True)
                    page.reload()
                    expect(page.locator("pre mark")).to_have_text(TEXT)
                    expect(page.get_by_text("آخرین بازبینی سند: 1",exact=False)).to_be_visible()
                    expect(page.get_by_text("متن بازبینی جدید بدون انتشار.",exact=True)).to_have_count(0)
                    assert page.request.get(witness_url,headers={"Origin":"https://not-local.example"}).status==403
                    page.screenshot(path=out/"pinned-witness.png",full_page=True)
                    print("PASS: active citation opens exact pinned review even after newer draft",flush=True)
                    # Remove one document from membership, then explicitly retire it.
                    paper = next(d for d in state["documents"] if d["source"]["name"] != "table.pdf")
                    request = page.request.post(url + "/factory/api/build", headers={"X-Factory": token},
                        data={"corpus":"fixture","mode":"remove","selection":[paper["id"]],"expected":draft["id"]})
                    assert request.status == 202, request.text()
                    service.worker.join(timeout=30)
                    removal = service.get(request.json()["id"])
                    assert removal["phase"] == "staged", removal
                    target = removal["draft"]["id"]
                    assert active_versions(db)[0]["active_id"] == draft["id"]
                    page.goto(url + "/versions")
                    target_row = page.locator("tr").filter(has=page.locator(f'code[title="{target}"]'))
                    target_row.get_by_role("link", name="بررسی بازنشستگی منابع حذف‌شده").click()
                    expect(page.get_by_role("heading", name="بازنشستگی منابع حذف‌شده")).to_be_visible()
                    # The removed-source list and the closure list both name this source.
                    expect(page.get_by_role("listitem").filter(has_text="paper.zip/paper.md")).to_have_count(2)
                    expect(page.get_by_text("paper.zip/paper.md", exact=True)).to_be_visible()
                    expect(page.get_by_text("فیزیکی پاک نمی‌شوند", exact=False)).to_be_visible()
                    page.screenshot(path=out / "retirement-preview.png", full_page=True)
                    # The action is unavailable without an explicit checkbox.
                    form = page.locator('form[action="/versions"]')
                    fields = {e.get_attribute("name"):e.get_attribute("value")
                              for e in form.locator('input[type="hidden"]').all()}
                    assert page.request.post(url+"/versions", form=fields).status == 409
                    assert page.request.post(url+"/versions", form={**fields,"ack":"retire","preview":"0"*64}).status == 409
                    assert active_versions(db)[0]["active_id"] == draft["id"]
                    form.locator('input[name="ack"]').check()
                    form.get_by_role("button", name="فعال‌سازی همراه بازنشستگی").click()
                    expect(page.get_by_role("status")).to_contain_text("نسخهٔ فعال پایلوت تغییر کرد")
                    assert active_versions(db)[0]["active_id"] == target
                    old_row = page.locator("tr").filter(has=page.locator(f'code[title="{draft["id"]}"]'))
                    with page.expect_response(lambda r:r.url.endswith("/versions") and r.request.method=="POST") as blocked:
                        old_row.get_by_role("button", name="بازگشت آزمایشی").click()
                    assert blocked.value.status == 409
                    assert active_versions(db)[0]["active_id"] == target
                    assert not chat_history(db,"fixture")
                    retired_witness=page.request.get(witness_url)
                    assert retired_witness.status==404 and TEXT not in retired_witness.text()
                    page.goto(url + "/factory/evidence?corpus=fixture")
                    page.locator("#evidence-question").fill("جرم آزمایش")
                    page.get_by_role("button", name="جست‌وجوی شواهد").click()
                    expect(page.get_by_text("شاهدی با تطابق واژگانی پیدا نشد.", exact=True)).to_be_visible()
                    assert (service.root / paper["stored"]).is_file()
                    page.screenshot(path=out / "retirement-no-evidence.png", full_page=True)
                    print("PASS: explicit retirement preview and acknowledgement, old rollback blocked, active evidence/history hidden, original retained", flush=True)
                    # Real UI: reproduce the exact supervisor-reported gap.
                    page.goto(url+"/factory/corpora")
                    page.locator("#corpus-id").fill("mixed")
                    page.locator("#corpus-label").fill("آزمایش صفحه اسکن")
                    page.get_by_role("button",name="ایجاد پیکره").click()
                    page.wait_for_url("**/factory/upload?corpus=mixed")
                    page.locator("#sources").set_input_files(mixed)
                    page.get_by_role("button",name="شروع تبدیل",exact=True).click()
                    expect(page.get_by_text("آمادهٔ بازبینی",exact=True)).to_be_visible(timeout=60000)
                    page.get_by_role("link",name="بازبینی سندها").click()
                    page.get_by_role("row",name="mixed.pdf").get_by_role("link",name="بازبینی",exact=True).click()
                    page.locator("#reviewer").fill("Fixture review")
                    page.locator("#review-note").fill("Page one only")
                    page.get_by_text("متن Markdown و ثبت اصلاح",exact=True).click()
                    area=page.locator("#markdown-editor")
                    area.fill(area.input_value().replace("Native measurement","Native measured value"))
                    page.get_by_role("button",name="ذخیرهٔ بازبینی جدید").click()
                    expect(page.get_by_text("بازبینی ۱",exact=False)).to_be_visible()
                    page.locator("#reviewer").fill("Fixture review")
                    page.locator("#review-note").fill("Unrelated edit")
                    with page.expect_response(lambda r:r.url.endswith("/review") and r.request.method=="POST") as denied:
                        page.get_by_role("button",name="تأیید تبدیل").click()
                    assert denied.value.status==400 and denied.value.json()["error"]=="ocr_page_transcription_required"
                    page.locator("#scan-page-2").fill("Missing scanned measurement: 999 kg")
                    page.locator("#scan-attest-2").check()
                    page.locator("#confirm-numbers").check()
                    page.locator("#review-note").fill("Page two compared with fixture source")
                    page.get_by_role("button",name="ثبت بازخوانی صفحات اسکن").click()
                    expect(page.get_by_text("بازبینی ۲",exact=False)).to_be_visible()
                    page.locator("#reviewer").fill("Fixture review")
                    page.locator("#review-note").fill("Both fixture pages")
                    page.get_by_role("button",name="تأیید تبدیل").click()
                    expect(page.get_by_text("تأییدشده",exact=True)).to_be_visible()
                    page.screenshot(path=out/"explicit-scan-review.png",full_page=True)
                    page.get_by_role("link",name="ساخت دانش پیکره").click()
                    page.locator("#membership-mode").select_option("replace")
                    page.locator("#available-docs input[type=checkbox]").check()
                    page.locator("#build-submit").click()
                    expect(page.locator(".job .tag")).to_have_text("پیش‌نویس ثبت شد",timeout=60000)
                    state=page.request.get(url+"/factory/api/state").json()
                    scan_job=next(j for j in state["jobs"] if j["kind"]=="index" and j["corpus"]=="mixed")
                    scan_target=scan_job["draft"]["id"]
                    page.goto(url+"/versions")
                    page.locator("tr").filter(has=page.locator(f'code[title="{scan_target}"]')).get_by_role("button",name="فعال‌سازی آزمایشی").click()
                    expect(page.get_by_role("status")).to_contain_text("نسخهٔ فعال پایلوت تغییر کرد")
                    page.goto(url+"/factory/evidence?corpus=mixed")
                    page.locator("#evidence-question").fill("999")
                    with page.expect_response(lambda r:r.url.endswith("/api/evidence")) as found:
                        page.get_by_role("button",name="جست‌وجوی شواهد").click()
                    witness=next(h["evidence"] for h in found.value.json()["hits"] if "999 kg" in h["evidence"]["quote"])
                    assert witness["part"]=="page:2:manual-transcription:review:2" and witness["part_bbox"] is None
                    expect(page.locator(".evidence-hit blockquote").first).to_contain_text("999 kg")
                    page.screenshot(path=out/"explicit-scan-evidence.png",full_page=True)
                    print("PASS: browser unrelated correction denied; explicit page transcription, approval, activation and page-only evidence",flush=True)
                    # Exercise the actual newly visible page-risk UI, not just Python review.
                    page.goto(url+"/factory/corpora")
                    page.locator("#corpus-id").fill("digit-risk")
                    page.locator("#corpus-label").fill("آزمایش رقم PDF")
                    page.get_by_role("button",name="ایجاد پیکره").click()
                    page.wait_for_url("**/factory/upload?corpus=digit-risk")
                    page.locator("#sources").set_input_files(digit_pdf)
                    page.get_by_role("button",name="شروع تبدیل",exact=True).click()
                    expect(page.get_by_text("آمادهٔ بازبینی",exact=True)).to_be_visible(timeout=60000)
                    page.get_by_role("link",name="بازبینی سندها").click()
                    page.get_by_role("row",name="digit-risk.pdf").get_by_role("link",name="بازبینی",exact=True).click()
                    expect(page.get_by_role("heading",name="جایگزینی کامل صفحات مشکوک")).to_be_visible()
                    expect(page.locator("#markdown-editor")).to_have_count(0)
                    page.locator("#reviewer").fill("Fixture review")
                    page.locator("#review-note").fill("Do not approve incorrect extraction")
                    with page.expect_response(lambda r:r.url.endswith("/review") and r.request.method=="POST") as blocked:
                        page.get_by_role("button",name="تأیید تبدیل").click()
                    assert blocked.value.status==400 and blocked.value.json()["error"]=="pdf_page_repair_required"
                    with page.expect_response(lambda r:"/pdf-page?number=2" in r.url) as raster:
                        page.get_by_role("button",name="نمایش اصل همین صفحه").click()
                    assert raster.value.status==200 and raster.value.headers["content-type"]=="image/png"
                    page.wait_for_function("document.querySelector('#pdf-page-image').naturalWidth > 0")
                    region=page.locator("#digit-risk-regions")
                    expect(region).to_be_visible()
                    expect(region.get_by_role("cell",name="۱",exact=True)).to_have_count(1)
                    expect(region.get_by_role("cell",name="۶",exact=True)).to_have_count(1)
                    expect(page.locator(".pdf-extracted")).to_contain_text("1234517890")
                    page.screenshot(path=out/"digit-risk-regions.png",full_page=True)
                    page.locator("#repair-page-2").fill("1234567890")
                    page.locator("#repair-attest-2").check()
                    with page.expect_response(lambda r:r.url.endswith("/review") and r.request.method=="POST") as no_numeric_ack:
                        page.get_by_role("button",name="ثبت بازخوانی صفحات مشکوک").click()
                    assert no_numeric_ack.value.status==400 and no_numeric_ack.value.json()["error"]=="numeric_change_confirmation_required"
                    page.locator("#confirm-numbers").check()
                    page.locator("#review-note").fill("Known authored fixture; compared original page")
                    page.get_by_role("button",name="ثبت بازخوانی صفحات مشکوک").click()
                    expect(page.get_by_text("بازبینی ۱",exact=False)).to_be_visible()
                    detail=page.request.get(url+"/factory/api/docs/"+re.search(r"doc=([a-f0-9]+)",page.url)[1]).json()
                    assert "1234517890" not in detail["markdown"] and "1234567890" in detail["markdown"]
                    prior=detail
                    page.locator("#repair-extra-page").fill("1")
                    page.locator("#repair-add-page").click()
                    expect(page.locator("#repair-page-1")).to_be_visible()
                    page.locator("#repair-page-1").fill("untouched measurement")
                    page.locator("#repair-attest-1").check()
                    expect(page.locator("#repair-attest-2")).not_to_be_checked()
                    page.locator("#reviewer").fill("Fixture review")
                    page.locator("#review-note").fill("Additional original page compared")
                    with page.expect_response(lambda r:r.url.endswith("/review") and r.request.method=="POST") as expanded:
                        page.get_by_role("button",name="ثبت بازخوانی صفحات مشکوک").click()
                    assert expanded.value.status==200,expanded.value.text()
                    expect(page.get_by_text("بازبینی ۲",exact=False)).to_be_visible()
                    detail=page.request.get(url+"/factory/api/docs/"+re.search(r"doc=([a-f0-9]+)",page.url)[1]).json()
                    assert detail["sidecar"]["repair_required_pages"]==[1,2]
                    assert detail["sidecar"]["correction"]["submitted_pages"]==[1]
                    assert detail["sidecar"]["correction"]["carried_pages"]==[2]
                    assert next(b for b in detail["sidecar"]["blocks"] if b["page"]==2)["id"]==next(b for b in prior["sidecar"]["blocks"] if b["page"]==2)["id"]
                    print("PASS: additional original page review preserves already pinned page and coverage",flush=True)
                    page.locator("#reviewer").fill("Fixture review")
                    page.locator("#review-note").fill("Known source only, not product acceptance")
                    page.get_by_role("button",name="تأیید تبدیل").click()
                    expect(page.get_by_text("تأییدشده",exact=True)).to_be_visible()
                    page.get_by_role("link",name="ساخت دانش پیکره").click()
                    page.locator("#membership-mode").select_option("replace")
                    page.locator("#available-docs input[type=checkbox]").check()
                    page.locator("#build-submit").click()
                    expect(page.locator(".job .tag")).to_have_text("پیش‌نویس ثبت شد",timeout=60000)
                    state=page.request.get(url+"/factory/api/state").json()
                    digit_job=next(j for j in state["jobs"] if j["kind"]=="index" and j["corpus"]=="digit-risk")
                    digit_target=digit_job["draft"]["id"]
                    page.goto(url+"/versions")
                    page.locator("tr").filter(has=page.locator(f'code[title="{digit_target}"]')).get_by_role("button",name="فعال‌سازی آزمایشی").click()
                    expect(page.get_by_role("status")).to_contain_text("نسخهٔ فعال پایلوت تغییر کرد")
                    page.goto(url+"/factory/evidence?corpus=digit-risk")
                    page.locator("#evidence-question").fill("1234567890")
                    with page.expect_response(lambda r:r.url.endswith("/api/evidence")) as found:
                        page.get_by_role("button",name="جست‌وجوی شواهد").click()
                    witness,=[h["evidence"] for h in found.value.json()["hits"] if "1234567890" in h["evidence"]["quote"]]
                    assert witness["part"]=="page:2:manual-transcription:block:1:review:2" and witness["part_bbox"] is None
                    assert detail["markdown"][witness["start"]:witness["end"]]==witness["quote"]
                    expect(page.locator(".evidence-hit blockquote").first).to_contain_text("1234567890")
                    with page.expect_response(lambda r:"/factory/api/witness-page?" in r.url) as original:
                        page.get_by_role("link",name="بررسی منشأ همین شاهد").first.click()
                    assert original.value.status==200 and original.value.headers["content-type"]=="image/png"
                    assert original.value.body().startswith(b"\x89PNG\r\n\x1a\n")
                    expect(page.locator("pre mark")).to_have_text("1234567890")
                    expect(page.get_by_role("heading",name="تصویر اصل صفحه 2")).to_be_visible()
                    assert page.locator(".pdf-original img").evaluate("img => img.decode().then(() => img.naturalWidth > 0)")
                    expect(page.get_by_text("1234517890",exact=True)).to_have_count(0)
                    page.screenshot(path=out/"pinned-pdf-witness.png",full_page=True)
                    page.goto(url+"/factory/evidence?corpus=digit-risk")
                    page.locator("#evidence-question").fill("1234517890")
                    with page.expect_response(lambda r:r.url.endswith("/api/evidence")) as absent:
                        page.get_by_role("button",name="جست‌وجوی شواهد").click()
                    assert absent.value.json()["hits"]==[]
                    page.screenshot(path=out/"digit-risk-repaired-no-old-evidence.png",full_page=True)
                    print("PASS: browser numeric-risk locations and original PNG; repair acknowledgement; exact replacement and old number absent",flush=True)
                    assert not errors, errors
                    browser.close()
                    print("PASS: real browser cancel/retry -> review -> explicit fixture index -> CAS confirm -> local evidence -> fixture chat and SQL history")
            finally:
                release.set()
                service.close()
                server.shutdown()
                thread.join(timeout=10)
                assert not thread.is_alive()


if __name__ == "__main__":
    main()
